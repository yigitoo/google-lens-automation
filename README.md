# GoogleLens - Enterprise Image Analysis Platform

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![Imports: isort](https://img.shields.io/badge/%20imports-isort-%231674b1?style=flat&labelColor=ef8336)](https://pycqa.github.io/isort/)

A comprehensive, enterprise-grade platform for extracting, analyzing, and processing visual data from Google Lens with advanced AI capabilities, robust database management, and scalable architecture.

## 🚀 Features

### Core Functionality
- **Advanced Image Scraping**: Extract text, links, descriptions, and similar images from Google Lens
- **Multi-format Support**: Handle JPG, PNG, WebP, BMP, TIFF, and more
- **Batch Processing**: Process multiple images concurrently with configurable workers
- **Enhanced OCR**: Multi-language text extraction with confidence scoring

### Enterprise Features
- **RESTful API**: FastAPI-based API with automatic documentation
- **Database Management**: SQLAlchemy ORM with PostgreSQL and SQLite support
- **Caching System**: Redis-based caching for improved performance
- **Monitoring & Metrics**: Prometheus metrics and structured logging
- **Security**: JWT authentication, CORS, and input validation
- **Background Processing**: Celery-based task queue for async operations

### Development & Operations
- **CLI Interface**: Rich command-line interface with progress tracking
- **Configuration Management**: Environment-based configuration with validation
- **Logging**: Structured logging with JSON support and file rotation
- **Testing**: Comprehensive test suite with pytest
- **Documentation**: Auto-generated API documentation
- **Docker Support**: Containerized deployment

## 📋 Requirements

- Python 3.8+
- Chrome/Chromium browser
- ChromeDriver
- Redis (optional, for caching)
- PostgreSQL (optional, for production)

## 🛠 Installation

### Quick Start

```bash
# Clone the repository
git clone https://github.com/googlens/googlens.git
cd googlens

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e .

# Install development dependencies (optional)
pip install -e ".[dev]"

# Copy environment configuration
cp env.example .env

# Initialize database
googlens system status
```

### Production Installation

```bash
# Install with production dependencies
pip install -e ".[production]"

# Configure environment variables
cp env.example .env
# Edit .env with production settings

# Run database migrations
alembic upgrade head

# Start the API server
googlens-server
```

## 🚀 Usage

### Command Line Interface

```bash
# Scrape a single image
googlens scrape single image.jpg --enhanced --output results.json

# Batch process images
googlens scrape batch ./images/ --workers 4 --enhanced

# List scraped data
googlens data list --limit 20

# Show system status
googlens system status

# Get statistics
googlens system stats
```

### API Usage

```bash
# Start the API server
googlens-server

# Access API documentation
open http://localhost:8000/docs

# Scrape an image via API
curl -X POST "http://localhost:8000/api/v1/scrape" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"image_path": "/path/to/image.jpg", "enhanced": true}'

# Get scraped data
curl -X GET "http://localhost:8000/api/v1/data" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### Python API

```python
from googlens import GoogleLensScraper, EnhancedGoogleLensScraper

# Basic scraping
scraper = GoogleLensScraper()
result = scraper.scrape_image("image.jpg")
print(f"Detected text: {result.detected_text}")

# Enhanced scraping
enhanced_scraper = EnhancedGoogleLensScraper()
result = enhanced_scraper.scrape_image_enhanced("image.jpg")
print(f"Links found: {len(result.links)}")

# Cleanup
scraper.close()
```

## ⚙️ Configuration

### Environment Variables

Copy `env.example` to `.env` and configure:

```bash
# Database
DB_URL=postgresql://user:pass@localhost/googlens

# Redis
REDIS_URL=redis://localhost:6379/0

# API Settings
API_HOST=0.0.0.0
API_PORT=8000

# Security
SECURITY_SECRET_KEY=your-secret-key-here
```

### Configuration Categories

- **Database**: Connection pooling, SSL, and optimization settings
- **Scraping**: Browser settings, timeouts, and rate limiting
- **Image Processing**: Quality, formats, and OCR settings
- **Logging**: Levels, formats, and file rotation
- **Security**: JWT, CORS, and authentication settings
- **Monitoring**: Metrics, health checks, and profiling

## 🏗 Architecture

### Project Structure

```
googlens/
├── api/                    # FastAPI server and endpoints
├── cli/                    # Command-line interface
├── config/                 # Configuration management
├── core/                   # Core functionality
│   ├── database.py        # Database management
│   ├── scraper.py         # Basic scraper
│   └── enhanced_scraper.py # Enhanced scraper
├── models/                 # Database models
├── services/               # Business logic services
├── utils/                  # Utilities and helpers
├── workers/                # Background task workers
└── tests/                  # Test suite
```

### Key Components

1. **Core Scrapers**: Handle Google Lens interaction and data extraction
2. **Database Layer**: SQLAlchemy models with proper relationships and indexing
3. **API Layer**: FastAPI endpoints with authentication and validation
4. **CLI Interface**: Rich command-line interface for direct interaction
5. **Configuration**: Centralized settings management with environment support
6. **Logging**: Structured logging with multiple output formats
7. **Monitoring**: Metrics collection and health monitoring

## 🔧 Development

### Setup Development Environment

```bash
# Install development dependencies
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install

# Run tests
pytest

# Run linting
black googlens/
isort googlens/
flake8 googlens/
mypy googlens/
```

### Code Quality

- **Black**: Code formatting
- **isort**: Import sorting
- **flake8**: Linting
- **mypy**: Type checking
- **pre-commit**: Git hooks

### Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=googlens

# Run specific test file
pytest tests/test_scraper.py

# Run with verbose output
pytest -v
```

## 📊 Monitoring & Observability

### Metrics

The application exposes Prometheus metrics at `/metrics`:

- HTTP request counts and durations
- Scraping success/failure rates
- Database connection pool statistics
- Processing times and throughput

### Logging

Structured logging with multiple formats:

```python
import logging
from googlens.utils.logging import get_logger

logger = get_logger(__name__)
logger.info("Processing image", image_path="example.jpg", status="success")
```

### Health Checks

```bash
# Check system health
curl http://localhost:8000/health

# Get metrics
curl http://localhost:8000/metrics
```

## 🚀 Deployment

### Docker Deployment

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY . .

RUN pip install -e ".[production]"

EXPOSE 8000
CMD ["googlens-server"]
```

### Production Checklist

- [ ] Configure production database (PostgreSQL)
- [ ] Set up Redis for caching
- [ ] Configure proper logging
- [ ] Set secure secret keys
- [ ] Enable SSL/TLS
- [ ] Set up monitoring and alerting
- [ ] Configure backup strategy
- [ ] Set up CI/CD pipeline

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Guidelines

- Follow PEP 8 style guidelines
- Add tests for new features
- Update documentation
- Use type hints
- Write meaningful commit messages

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🆘 Support

- **Documentation**: [https://googlens.readthedocs.io/](https://googlens.readthedocs.io/)
- **Issues**: [GitHub Issues](https://github.com/googlens/googlens/issues)
- **Discussions**: [GitHub Discussions](https://github.com/googlens/googlens/discussions)

## 🙏 Acknowledgments

- Google Lens for providing the underlying image analysis capabilities
- FastAPI for the excellent web framework
- SQLAlchemy for robust database management
- Rich for beautiful CLI interfaces
- All contributors and users of this project

---

**Note**: This tool is for educational and research purposes. Please respect Google's terms of service and use responsibly.
