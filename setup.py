"""Shim so older pip/setuptools (no PEP 621 support) can do an editable install.

pyproject.toml holds the real metadata; the src layout is repeated here for old tooling.
"""
from setuptools import find_packages, setup

setup(
    name="profile-enrichment",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages("src"),
    python_requires=">=3.9",
)
