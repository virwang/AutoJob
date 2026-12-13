#!/bin/sh
# App Service startup command: sh deploy/azure_demo.sh   (fictional jobs only)
export DEMO_MODE=1
flask --app jobmatch.app seed-demo
exec waitress-serve --listen=0.0.0.0:8000 --call jobmatch.app:create_app
