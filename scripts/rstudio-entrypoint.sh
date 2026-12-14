#!/bin/bash
# Entrypoint for ghcr.io/hypertidy/gdal-r-rstudio.
#
# With the default command (rserver) it sets up the login user and starts
# RStudio Server in the foreground. Any other command runs as given, so
# `docker run --rm -ti ghcr.io/hypertidy/gdal-r-rstudio bash` is still a root
# shell like the rest of the chain.
#
# Environment (names follow rocker/rstudio where they overlap):
#   USER           login name (default rstudio)
#   PASSWORD       login password; if unset, a random one is generated and
#                  printed to the log
#   USERID/GROUPID uid/gid of the login user (default 1000/1000), so files
#                  written to a bind mount belong to you on the host
#   DISABLE_AUTH   true: no sign-in page, every visitor is USER. Only for a
#                  port bound to 127.0.0.1
#   ROOT           true: give USER passwordless sudo
set -euo pipefail

if [ "${1:-}" != "rserver" ] && [ "${1:-}" != "/usr/lib/rstudio-server/bin/rserver" ]; then
    exec "$@"
fi

USER_NAME="${USER:-rstudio}"
[ "$USER_NAME" = "root" ] && USER_NAME=rstudio
USERID="${USERID:-1000}"
GROUPID="${GROUPID:-1000}"

if [ "$USERID" -lt 1000 ]; then
    echo "USERID must be 1000 or more (RStudio Server refuses lower uids)" >&2
    exit 1
fi

# -- login user ---------------------------------------------------------------
if [ "$USER_NAME" != "rstudio" ] && id rstudio >/dev/null 2>&1 && ! id "$USER_NAME" >/dev/null 2>&1; then
    usermod -l "$USER_NAME" -d "/home/$USER_NAME" -m rstudio
    groupmod -n "$USER_NAME" rstudio 2>/dev/null || true
fi
if ! id "$USER_NAME" >/dev/null 2>&1; then
    useradd -m -s /bin/bash "$USER_NAME"
fi
if [ "$(id -g "$USER_NAME")" != "$GROUPID" ]; then
    grp="$(id -gn "$USER_NAME")"
    if getent group "$GROUPID" >/dev/null; then
        usermod -g "$GROUPID" "$USER_NAME"
    else
        groupmod -g "$GROUPID" "$grp"
    fi
fi
if [ "$(id -u "$USER_NAME")" != "$USERID" ]; then
    usermod -u "$USERID" "$USER_NAME"
fi
usermod -a -G staff "$USER_NAME"
USER_HOME="$(getent passwd "$USER_NAME" | cut -d: -f6)"
mkdir -p "$USER_HOME"
# only the top level: a bind mount below it keeps its own ownership
chown "$USERID:$GROUPID" "$USER_HOME"

if [ "${ROOT:-false}" = "true" ]; then
    echo "$USER_NAME ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/rstudio-user
    chmod 440 /etc/sudoers.d/rstudio-user
fi

# -- password / auth ----------------------------------------------------------
if [ "${DISABLE_AUTH:-false}" = "true" ]; then
    set -- "$@" --auth-none=1 --server-user="$USER_NAME"
    echo "RStudio Server: authentication disabled, sessions run as $USER_NAME"
else
    if [ -z "${PASSWORD:-}" ]; then
        PASSWORD="$(tr -dc 'A-Za-z0-9' < /dev/urandom | head -c 16)"
        echo "RStudio Server: no PASSWORD set, generated one"
        echo "  user:     $USER_NAME"
        echo "  password: $PASSWORD"
    fi
    echo "$USER_NAME:$PASSWORD" | chpasswd
fi

# -- environment for R sessions -----------------------------------------------
# rsession does not inherit the container's environment, so the ENV of the
# chain (PATH with /opt/gdal-py/bin and TinyTeX, RETICULATE_PYTHON, GDAL and
# PROJ settings, ...) and anything given with -e would be lost. Write it to
# Renviron.site for R, and to a profile script for the RStudio terminal.
skip='^(HOME|USER|USERID|GROUPID|PASSWORD|DISABLE_AUTH|ROOT|HOSTNAME|PWD|OLDPWD|SHLVL|TERM|_|DEBIAN_FRONTEND)$'
renv=/etc/R/Renviron.site
begin='# >>> gdal-r-rstudio environment >>>'
end='# <<< gdal-r-rstudio environment <<<'
touch "$renv"
sed -i "/^$begin\$/,/^$end\$/d" "$renv"
profile=/etc/profile.d/gdal-r-rstudio.sh
{
    echo "$begin"
    : > "$profile"
    while IFS= read -r -d '' kv; do
        name="${kv%%=*}"
        value="${kv#*=}"
        [[ "$name" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        [[ "$name" =~ $skip ]] && continue
        case "$value" in *"'"*|*$'\n'*) continue ;; esac
        echo "$name='$value'"
        printf 'export %s=%q\n' "$name" "$value" >> "$profile"
    done < /proc/self/environ
    echo "$end"
} >> "$renv"

# A runtime package overlay (R_LIBS_USER on a volume, as in compose.yaml) is
# created by Docker as root; hand it to the login user so installs work.
if [ -n "${R_LIBS_USER:-}" ] && [ -d "$R_LIBS_USER" ]; then
    chown "$USERID:$GROUPID" "$R_LIBS_USER"
fi

# A fresh cookie key per container (see the Dockerfile).
rm -f /var/lib/rstudio-server/secure-cookie-key

echo "RStudio Server on port 8787"
exec "$@"
