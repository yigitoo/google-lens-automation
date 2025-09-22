from setuptools import setup, find_packages
import os

# Read the README file
with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

# Read requirements from requirements.txt
def read_requirements(filename):
    with open(filename, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip() and not line.startswith('#')]

# Get version from __init__.py
def get_version():
    version_file = os.path.join("googlens", "__init__.py")
    with open(version_file, 'r', encoding='utf-8') as f:
        for line in f:
            if line.startswith('__version__'):
                return line.split('=')[1].strip().strip('"\'')
    return "1.0.0"

setup(
    name="googlens",
    version=get_version(),
    author="GoogleLens Team",
    author_email="support@googlens.com",
    description="Enterprise-grade Google Lens data extraction and analysis platform",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/googlens/googlens",
    project_urls={
        "Bug Tracker": "https://github.com/googlens/googlens/issues",
        "Documentation": "https://googlens.readthedocs.io/",
        "Source Code": "https://github.com/googlens/googlens",
    },
    packages=find_packages(include=["googlens", "googlens.*"]),
    include_package_data=True,
    package_data={
        "googlens": ["config/*.yaml", "config/*.json", "templates/*.html", "static/*"],
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "Intended Audience :: Science/Research",
        "Intended Audience :: Information Technology",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Internet :: WWW/HTTP :: Browsers",
        "Topic :: Multimedia :: Graphics :: Graphics Conversion",
        "Topic :: Text Processing :: Linguistic",
    ],
    python_requires=">=3.8",
    install_requires=read_requirements("requirements.txt"),
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "pytest-asyncio>=0.21.0",
            "black>=23.0.0",
            "isort>=5.12.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
            "pre-commit>=3.0.0",
            "tox>=4.0.0",
            "sphinx>=6.0.0",
            "sphinx-rtd-theme>=1.2.0",
        ],
        "production": [
            "gunicorn>=21.0.0",
            "uvicorn>=0.20.0",
            "redis>=4.5.0",
            "celery>=5.3.0",
            "prometheus-client>=0.17.0",
            "structlog>=23.0.0",
        ],
        "ml": [
            "torch>=2.0.0",
            "torchvision>=0.15.0",
            "transformers>=4.30.0",
            "scikit-learn>=1.3.0",
            "tensorflow>=2.13.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "googlens=googlens.cli.main:main",
            "googlens-server=googlens.api.server:main",
            "googlens-worker=googlens.workers.celery_worker:main",
        ],
    },
    keywords=[
        "google-lens", "image-analysis", "ocr", "computer-vision",
        "web-scraping", "data-extraction", "ai", "machine-learning"
    ],
    zip_safe=False,
)
