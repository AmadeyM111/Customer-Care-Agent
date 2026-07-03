#!/bin/sh
set -eu

docker build \
  --tag customer-care-agent:local \
  --file ci_cd/docker/customer-care-agent.Dockerfile \
  .
