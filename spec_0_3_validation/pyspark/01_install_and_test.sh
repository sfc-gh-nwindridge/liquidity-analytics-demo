#!/bin/bash
# SPEC 0.3: PySpark Environment Setup & Validation
# Run from terminal in the SFsql conda environment
# Usage: conda activate SFsql && bash 01_install_and_test.sh

set -e

echo "=== SPEC 0.3: PySpark Validation ==="
echo "Python version (must be 3.10-3.12):"
python --version

echo ""
echo "Installing snowpark-connect and pyspark..."
pip install --upgrade 'snowpark-connect[jdk]'
pip install pyspark==3.5.6

echo ""
echo "Verifying installations..."
pip show snowpark-connect | grep -E "Name|Version"
pip show pyspark | grep -E "Name|Version"

echo ""
echo "Running PySpark validation test..."
python 02_pyspark_hello_world.py

echo ""
echo "=== PySpark validation complete ==="
