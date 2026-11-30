# Sourced by every bash in the coding container (BASH_ENV and ~/.bashrc).
# The local environment runs on the host, so services are reached through
# host.docker.internal. Ports come from .env (read as data, never executed),
# falling back to the defaults in .env.example.

_nyc_env_file=/workspaces/nyc-residential-registry/.env

_nyc_port() {
  local value=""
  if [ -f "$_nyc_env_file" ]; then
    value=$(grep -E "^$1=[0-9]+\s*$" "$_nyc_env_file" | tail -n 1 | cut -d= -f2 | tr -d '[:space:]')
  fi
  echo "${value:-$2}"
}

export POSTGRES_HOST=host.docker.internal
export POSTGRES_PORT="$(_nyc_port POSTGRES_PORT 5432)"
export S3_ENDPOINT_URL="http://host.docker.internal:$(_nyc_port S3_PORT 8333)"
export AIRFLOW_URL="http://host.docker.internal:$(_nyc_port AIRFLOW_PORT 8080)"

unset -f _nyc_port
unset _nyc_env_file
