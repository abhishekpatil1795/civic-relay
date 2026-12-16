#!/bin/sh
set -eu
umask 077
set -C
{
  for key in REPORTER_TOKEN REVIEWER_TOKEN AUDITOR_TOKEN DB_PASSWORD CACHE_PASSWORD; do
    echo "$key=$(openssl rand -hex 32)"
  done
} > .env
