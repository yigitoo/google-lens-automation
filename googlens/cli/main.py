"""
Command Line Interface for GoogleLens.

This module provides a comprehensive CLI for interacting with the GoogleLens
application, including image scraping, data management, and system administration.
"""

import os
import sys
import asyncio
from pathlib import Path
from typing import Optional, List, Dict, Any
import click
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.panel import Panel
from rich.text import Text
import json

from ..config.settings import get_settings
from ..utils.logging import get_logger, setup_logging
from ..core.database import get_database_manager
from ..core.scraper import GoogleLensScraper
from ..core.enhanced_scraper import EnhancedGoogleLensScraper
from ..models.scraped_data import ScrapedData, ScrapedDataResponse

# Initialize console for rich output
console = Console()

# Initialize logging
logger = get_logger(__name__)


def print_banner():
    """Print the application banner."""
    banner = Text("""
╔══════════════════════════════════════════════════════════════╗
║                    GoogleLens CLI v2.0.0                    ║
║              Enterprise Image Analysis Platform              ║
╚══════════════════════════════════════════════════════════════╝
""", style="bold blue")
    console.print(banner)


@click.group()
@click.option('--verbose', '-v', is_flag=True, help='Enable verbose logging')
@click.option('--config', '-c', type=str, help='Path to configuration file')
@click.pass_context
def cli(ctx, verbose: bool, config: Optional[str]):
    """
    GoogleLens - Enterprise Image Analysis Platform

    A comprehensive tool for extracting, analyzing, and processing visual data
    from Google Lens with advanced AI capabilities.
    """
    # Ensure context object exists
    ctx.ensure_object(dict)

    # Setup logging
    if verbose:
        setup_logging(level="DEBUG")
    else:
        setup_logging(level="INFO")

    # Load custom config if provided
    if config:
        os.environ['GOOGLELENS_CONFIG'] = config

    # Store settings in context
    ctx.obj['settings'] = get_settings()

    # Print banner on first run
    if not ctx.obj.get('banner_shown'):
        print_banner()
        ctx.obj['banner_shown'] = True


@cli.group()
def scrape():
    """Image scraping commands."""
    pass


@scrape.command()
@click.argument('image_path', type=click.Path(exists=True))
@click.option('--output', '-o', type=click.Path(), help='Output file path')
@click.option('--enhanced', '-e', is_flag=True, help='Use enhanced scraping features')
@click.option('--format', '-f', type=click.Choice(['json', 'csv', 'yaml']), default='json', help='Output format')
@click.pass_context
def single(ctx, image_path: str, output: Optional[str], enhanced: bool, format: str):
    """
    Scrape a single image using Google Lens.

    IMAGE_PATH: Path to the image file to scrape
    """
    settings = ctx.obj['settings']

    with console.status("[bold green]Scraping image...", spinner="dots"):
        try:
            # Initialize scraper
            if enhanced:
                scraper = EnhancedGoogleLensScraper()
            else:
                scraper = GoogleLensScraper()

            # Scrape image
            result = scraper.scrape_image(image_path)

            if result:
                # Display results
                display_scraping_results(result, image_path)

                # Save to file if requested
                if output:
                    save_results(result, output, format)
                    console.print(f"[green]Results saved to: {output}")
            else:
                console.print("[red]Scraping failed![/red]")
                sys.exit(1)

        except Exception as e:
            console.print(f"[red]Error: {str(e)}[/red]")
            logger.error("Error scraping image", error=str(e), image_path=image_path)
            sys.exit(1)
        finally:
            if 'scraper' in locals():
                scraper.close()


@scrape.command()
@click.argument('input_dir', type=click.Path(exists=True, file_okay=False))
@click.option('--output-dir', '-od', type=click.Path(), default='./results', help='Output directory')
@click.option('--workers', '-w', type=int, default=3, help='Number of worker processes')
@click.option('--enhanced', '-e', is_flag=True, help='Use enhanced scraping features')
@click.option('--format', '-f', type=click.Choice(['json', 'csv', 'yaml']), default='json', help='Output format')
@click.pass_context
def batch(ctx, input_dir: str, output_dir: str, workers: int, enhanced: bool, format: str):
    """
    Scrape multiple images in batch mode.

    INPUT_DIR: Directory containing images to scrape
    """
    settings = ctx.obj['settings']

    # Find image files
    image_extensions = ('.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tiff')
    image_files = []

    for ext in image_extensions:
        image_files.extend(Path(input_dir).glob(f"*{ext}"))
        image_files.extend(Path(input_dir).glob(f"*{ext.upper()}"))

    if not image_files:
        console.print("[red]No image files found in the specified directory![/red]")
        sys.exit(1)

    console.print(f"[blue]Found {len(image_files)} image files[/blue]")

    # Create output directory
    Path(output_dir).mkdir(parents=True, exist_ok=True)

    # Process images
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console
    ) as progress:
        task = progress.add_task("Scraping images...", total=len(image_files))

        try:
            # Initialize scraper
            if enhanced:
                scraper = EnhancedGoogleLensScraper()
            else:
                scraper = GoogleLensScraper()

            results = []
            successful = 0
            failed = 0

            for image_file in image_files:
                try:
                    result = scraper.scrape_image(str(image_file))
                    if result:
                        results.append(result)
                        successful += 1
                    else:
                        failed += 1
                except Exception as e:
                    logger.error(f"Error processing {image_file}: {str(e)}")
                    failed += 1

                progress.advance(task)

            # Save results
            if results:
                output_file = Path(output_dir) / f"batch_results.{format}"
                save_batch_results(results, output_file, format)
                console.print(f"[green]Batch processing completed![/green]")
                console.print(f"[blue]Successful: {successful}, Failed: {failed}[/blue]")
                console.print(f"[blue]Results saved to: {output_file}[/blue]")
            else:
                console.print("[red]No images were successfully processed![/red]")

        except Exception as e:
            console.print(f"[red]Error: {str(e)}[/red]")
            logger.error("Error in batch processing", error=str(e))
            sys.exit(1)
        finally:
            if 'scraper' in locals():
                scraper.close()


@cli.group()
def data():
    """Data management commands."""
    pass


@data.command()
@click.option('--limit', '-l', type=int, default=10, help='Number of records to show')
@click.option('--format', '-f', type=click.Choice(['table', 'json']), default='table', help='Output format')
@click.pass_context
def list(ctx, limit: int, format: str):
    """List scraped data records."""
    try:
        db_manager = get_database_manager()

        with db_manager.get_session() as session:
            records = session.query(ScrapedData).order_by(ScrapedData.timestamp.desc()).limit(limit).all()

            if format == 'table':
                display_data_table(records)
            else:
                data_list = [ScrapedDataResponse.from_orm(record).dict() for record in records]
                console.print_json(json.dumps(data_list, indent=2, default=str))

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        logger.error("Error listing data", error=str(e))
        sys.exit(1)


@data.command()
@click.argument('record_id', type=str)
@click.pass_context
def show(ctx, record_id: str):
    """Show details of a specific scraped data record."""
    try:
        db_manager = get_database_manager()

        with db_manager.get_session() as session:
            record = session.query(ScrapedData).filter(ScrapedData.id == record_id).first()

            if not record:
                console.print(f"[red]Record not found: {record_id}[/red]")
                sys.exit(1)

            display_record_details(record)

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        logger.error("Error showing record", error=str(e), record_id=record_id)
        sys.exit(1)


@data.command()
@click.argument('record_id', type=str)
@click.pass_context
def delete(ctx, record_id: str):
    """Delete a scraped data record."""
    try:
        db_manager = get_database_manager()

        with db_manager.get_session() as session:
            record = session.query(ScrapedData).filter(ScrapedData.id == record_id).first()

            if not record:
                console.print(f"[red]Record not found: {record_id}[/red]")
                sys.exit(1)

            session.delete(record)
            session.commit()

            console.print(f"[green]Record deleted successfully: {record_id}[/green]")

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        logger.error("Error deleting record", error=str(e), record_id=record_id)
        sys.exit(1)


@cli.group()
def system():
    """System administration commands."""
    pass


@system.command()
@click.pass_context
def status(ctx):
    """Show system status and health information."""
    settings = ctx.obj['settings']

    # Create status table
    table = Table(title="System Status")
    table.add_column("Component", style="cyan")
    table.add_column("Status", style="green")
    table.add_column("Details", style="white")

    # Check database
    try:
        db_manager = get_database_manager()
        db_healthy = db_manager.check_connection()
        db_info = db_manager.get_database_info()

        table.add_row(
            "Database",
            "✅ Connected" if db_healthy else "❌ Disconnected",
            f"Records: {db_info.get('table_counts', {}).get('scraped_data', 0)}"
        )
    except Exception as e:
        table.add_row("Database", "❌ Error", str(e))

    # Check settings
    table.add_row(
        "Configuration",
        "✅ Loaded",
        f"Environment: {settings.environment}"
    )

    # Check directories
    directories = ['data_dir', 'logs_dir', 'temp_dir']
    for dir_name in directories:
        dir_path = getattr(settings, dir_name)
        exists = dir_path.exists()
        table.add_row(
            f"Directory ({dir_name})",
            "✅ Exists" if exists else "❌ Missing",
            str(dir_path)
        )

    console.print(table)


@system.command()
@click.pass_context
def stats(ctx):
    """Show system statistics."""
    try:
        db_manager = get_database_manager()

        with db_manager.get_session() as session:
            total_records = session.query(ScrapedData).count()
            successful_records = session.query(ScrapedData).filter(ScrapedData.success == True).count()
            failed_records = session.query(ScrapedData).filter(ScrapedData.success == False).count()

            # Create stats table
            table = Table(title="System Statistics")
            table.add_column("Metric", style="cyan")
            table.add_column("Value", style="green")

            table.add_row("Total Records", str(total_records))
            table.add_row("Successful Scrapes", str(successful_records))
            table.add_row("Failed Scrapes", str(failed_records))
            table.add_row("Success Rate", f"{(successful_records/total_records*100):.1f}%" if total_records > 0 else "0%")

            console.print(table)

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        logger.error("Error getting statistics", error=str(e))
        sys.exit(1)


@system.command()
@click.pass_context
def optimize(ctx):
    """Optimize system performance."""
    try:
        db_manager = get_database_manager()

        with console.status("[bold green]Optimizing database...", spinner="dots"):
            success = db_manager.optimize_database()

            if success:
                console.print("[green]Database optimization completed successfully![/green]")
            else:
                console.print("[red]Database optimization failed![/red]")
                sys.exit(1)

    except Exception as e:
        console.print(f"[red]Error: {str(e)}[/red]")
        logger.error("Error optimizing system", error=str(e))
        sys.exit(1)


# Utility functions
def display_scraping_results(result, image_path: str):
    """Display scraping results in a formatted table."""
    table = Table(title=f"Scraping Results: {Path(image_path).name}")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("Detected Text", result.detected_text or "None")
    table.add_row("Descriptions", str(len(result.descriptions)))
    table.add_row("Links", str(len(result.links)))
    table.add_row("Similar Images", str(len(result.similar_images)))

    console.print(table)


def display_data_table(records: List[ScrapedData]):
    """Display scraped data in a table format."""
    table = Table(title="Scraped Data Records")
    table.add_column("ID", style="cyan")
    table.add_column("Image Path", style="white")
    table.add_column("Status", style="green")
    table.add_column("Timestamp", style="yellow")

    for record in records:
        status = "✅ Success" if record.success else "❌ Failed"
        table.add_row(
            record.id[:8] + "...",
            Path(record.image_path).name,
            status,
            record.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        )

    console.print(table)


def display_record_details(record: ScrapedData):
    """Display detailed information about a record."""
    table = Table(title=f"Record Details: {record.id}")
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")

    table.add_row("ID", record.id)
    table.add_row("Image Path", record.image_path)
    table.add_row("Image Size", f"{record.image_size} bytes" if record.image_size else "Unknown")
    table.add_row("Image Format", record.image_format or "Unknown")
    table.add_row("Status", "✅ Success" if record.success else "❌ Failed")
    table.add_row("Processing Time", f"{record.processing_time:.2f}s" if record.processing_time else "Unknown")
    table.add_row("Timestamp", record.timestamp.strftime("%Y-%m-%d %H:%M:%S"))
    table.add_row("Detected Text", record.detected_text or "None")
    table.add_row("Language", record.language or "Unknown")

    if record.error_message:
        table.add_row("Error Message", record.error_message)

    console.print(table)


def save_results(result, output_path: str, format: str):
    """Save scraping results to file."""
    data = {
        'detected_text': result.detected_text,
        'descriptions': result.descriptions,
        'links': result.links,
        'similar_images': result.similar_images
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        if format == 'json':
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        elif format == 'yaml':
            import yaml
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        elif format == 'csv':
            import csv
            writer = csv.writer(f)
            writer.writerow(['Field', 'Value'])
            for key, value in data.items():
                if isinstance(value, list):
                    writer.writerow([key, len(value)])
                else:
                    writer.writerow([key, value])


def save_batch_results(results: List, output_path: Path, format: str):
    """Save batch processing results to file."""
    data = []
    for result in results:
        data.append({
            'detected_text': result.detected_text,
            'descriptions': result.descriptions,
            'links': result.links,
            'similar_images': result.similar_images
        })

    with open(output_path, 'w', encoding='utf-8') as f:
        if format == 'json':
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)
        elif format == 'yaml':
            import yaml
            yaml.dump(data, f, default_flow_style=False, allow_unicode=True)
        elif format == 'csv':
            import csv
            if data:
                writer = csv.DictWriter(f, fieldnames=data[0].keys())
                writer.writeheader()
                for item in data:
                    # Flatten lists for CSV
                    flattened_item = {}
                    for key, value in item.items():
                        if isinstance(value, list):
                            flattened_item[key] = len(value)
                        else:
                            flattened_item[key] = value
                    writer.writerow(flattened_item)


def main():
    """Main entry point for the CLI."""
    try:
        cli()
    except KeyboardInterrupt:
        console.print("\n[yellow]Operation cancelled by user[/yellow]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {str(e)}[/red]")
        logger.error("Unexpected error in CLI", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
