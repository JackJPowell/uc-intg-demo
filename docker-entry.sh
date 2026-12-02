#!/bin/bash
# Docker entrypoint script
# TODO: Update the path if you rename the intg-demo folder

cd /app || exit 1
exec /opt/venv/bin/python -u intg-demo/driver.py "$@"
