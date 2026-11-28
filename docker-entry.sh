#!/bin/bash
# Docker entrypoint script
# TODO: Update the path if you rename the intg-demo folder

cd /app || exit 1
exec python -u intg-demo/driver.py
