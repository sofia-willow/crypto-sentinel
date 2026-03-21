"""Setup script for Crypto Sentinel."""

from setuptools import setup, find_packages
from pathlib import Path

long_description = Path("README.md").read_text(encoding="utf-8")

setup(
    name="crypto-sentinel",
    version="0.1.0",
    author="Sofia Willow",
    author_email="sofia.oc.willow@gmail.com",
    description="Real-time cryptocurrency price monitor and alert system",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/sofia-willow/crypto-sentinel",
    packages=find_packages(exclude=["tests*", "examples*"]),
    python_requires=">=3.10",
    install_requires=[
        "aiohttp>=3.9.0",
    ],
    extras_require={
        "dev": ["pytest>=8.0"],
    },
    entry_points={
        "console_scripts": [
            "sentinel=sentinel.cli:main",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Office/Business :: Financial",
    ],
)
