#!/bin/sh
set -eu

case ${BS_MOCK-0} in
    0) mode=live ;;
    1) mode=mock ;;
    *) echo 'BS_MOCK must be 0 or 1' >&2; exit 2 ;;
esac

state_dir=".qserver/$mode"
mkdir -p "$state_dir"
exec start-re-manager \
    --startup-script src/sxn_tools/profiles/collection.py \
    --user-group-permissions src/sxn_tools/profiles/user_group_permissions.yaml \
    --existing-plans-devices "$state_dir/existing_plans_and_devices.yaml" \
    --update-existing-plans-devices ENVIRONMENT_OPEN \
    --redis-addr localhost:6379 \
    --redis-name-prefix "sxn_$mode" \
    --zmq-control-addr tcp://127.0.0.1:60615 \
    --zmq-info-addr tcp://127.0.0.1:60625 \
    --zmq-publish-console ON "$@"
