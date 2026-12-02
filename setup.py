"""Shim so older pip and setuptools versions can do an editable install.

pyproject.toml holds the real metadata; this only repeats the src layout.
"""

from setuptools import find_packages, setup

setup(
    name="outcome-attribution",
    version="0.1.0",
    package_dir={"": "src"},
    packages=find_packages("src"),
    python_requires=">=3.9",
)
