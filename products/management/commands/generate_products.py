import os

from django.core.management.base import BaseCommand
from django.conf import settings

from products.tasks import generate_products

SITEMAP_DIR = os.path.join(settings.BASE_DIR, "static", "sitemaps")
MAX_URLS = 40000


class Command(BaseCommand):
    help = "Generate Products 10K"

    def add_arguments(self, parser):
        parser.add_argument("--batch_size", type=int, default=10000)
        parser.add_argument("--total", type=int, default=100000)

    def handle(self, *args, **options):
        generate_products.delay(
            batch_size=options["batch_size"], total=options["total"]
        )
