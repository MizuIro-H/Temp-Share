#!/bin/bash
# usage: run.sh file.js [timeout_ms]
"/c/Program Files/lceda-pro/lceda-pro.exe" invoke --session 0d447cf6-abae-474b-bc05-5b645b36c14f --code-file "$1" --timeout ${2:-120000}
