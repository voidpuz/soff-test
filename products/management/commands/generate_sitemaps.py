# shop/management/commands/update_sitemaps.py
import os
import gzip
from django.core.management.base import BaseCommand
from django.conf import settings
from products.models import Product
from datetime import datetime, timezone
from xml.etree.ElementTree import Element, SubElement, ElementTree, parse

SITEMAP_DIR = settings.SITEMAP_DIR
MAX_URLS = settings.MAX_SITEMAP_URLS_PER_FILE
SITE_URL = settings.BASE_URL


class Command(BaseCommand):
    help = "Incrementally update product sitemaps"

    def handle(self, *args, **options):
        os.makedirs(SITEMAP_DIR, exist_ok=True)

        last_update_time = self.get_last_sitemap_time()
        print("Last Update Time", last_update_time)
        if last_update_time:
            new_products = Product.objects.filter(
                updated_at__gt=last_update_time
            ).iterator()
        else:
            new_products = Product.objects.all().iterator()

        urls = [
            {
                "loc": f"{SITE_URL}/product/{p.slug}",
                "lastmod": datetime.now(timezone.utc).isoformat(),
                "image": p.image.url if hasattr(p.image, "url") else str(p.image),
            }
            for p in new_products
        ]

        if not urls:
            self.stdout.write("No new products found.")
            return

        # Find last sitemap file
        last_file, last_index, existing_count, root = self.get_last_sitemap()

        # Append/distribute
        self.distribute_urls(urls, last_file, last_index, existing_count, root)

        # Always regenerate sitemap.xml
        self.update_index()

        self.stdout.write(self.style.SUCCESS("Sitemaps updated."))

    # ---------------- Helpers ---------------- #

    def get_last_sitemap(self):
        """Return (filename, index, existing_count, root_element)."""
        path, last_file, last_index = self.get_last_file_path_index()
        if not path or not last_file or not last_index:
            return None, 0, 0, None

        with gzip.open(path, "rb") as f:
            tree = parse(f)
        root = tree.getroot()
        existing_count = len(
            root.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")
        )
        return last_file, last_index, existing_count, root

    def get_last_sitemap_time(self):
        path, _, _ = self.get_last_file_path_index()
        if not path:
            return None

        with gzip.open(path, "rb") as f:
            tree = parse(f)

        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        lastmods = tree.findall(".//sm:lastmod", ns)
        if not lastmods:
            return None

        last_time = lastmods[-1].text
        return datetime.fromisoformat(last_time)

    def get_last_file_path_index(self):
        files = [f for f in os.listdir(SITEMAP_DIR) if f.startswith("products_")]
        if not files:
            return None, None, 0

        indices = [int(f.split("_")[1].split(".")[0].split(".gz")[0]) for f in files]
        last_index = max(indices)
        last_file = f"products_{last_index}.xml.gz"
        path = os.path.join(SITEMAP_DIR, last_file)

        return path, last_file, last_index

    def distribute_urls(self, urls, last_file, last_index, existing_count, root):
        # Step 1: Gather all URLs that belong in the last file
        existing_urls = []
        if last_file:
            path = os.path.join(SITEMAP_DIR, last_file)
            try:
                with gzip.open(path, "rb") as f:
                    tree = parse(f)
                ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
                for url in tree.findall("sm:url", ns):
                    loc = url.find("sm:loc", ns).text
                    lastmod = url.find("sm:lastmod", ns).text
                    image_elem = url.find("image:image", {"image": "http://www.google.com/schemas/sitemap-image/1.1"})
                    image = image_elem.find("image:loc", {"image": "http://www.google.com/schemas/sitemap-image/1.1"}).text if image_elem is not None else None
                    existing_urls.append({
                        "loc": loc,
                        "lastmod": lastmod,
                        "image": image,
                    })
            except Exception as e:
                self.stderr.write(f"⚠️ Failed to parse {last_file}, ignoring: {e}")
                existing_urls = []

            # Remove last file so we can rebuild it
            try:
                os.remove(path)
            except FileNotFoundError:
                pass

        # Step 2: Merge existing + new
        all_urls = existing_urls + urls

        # Step 3: Rewrite last file + spillover
        while all_urls:
            chunk = all_urls[:MAX_URLS]
            all_urls = all_urls[MAX_URLS:]

            root = self.new_urlset()
            for data in chunk:
                self.add_url(root, data)

            file_name = f"products_{last_index}.xml.gz"
            self.write_xml(root, file_name)
            last_index += 1


    def new_urlset(self):
        return Element(
            "urlset",
            {
                "xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9",
                "xmlns:image": "http://www.google.com/schemas/sitemap-image/1.1",
            },
        )

    def add_url(self, root, data):
        url = SubElement(root, "url")
        SubElement(url, "loc").text = data["loc"]
        SubElement(url, "changefreq").text = "daily"
        SubElement(url, "lastmod").text = data["lastmod"]
        if data["image"]:
            img = SubElement(url, "image:image")
            SubElement(img, "image:loc").text = data["image"]

    def write_xml(self, root, file_name):
        path = os.path.join(SITEMAP_DIR, file_name)
        xml_bytes = self._xml_to_bytes(root)
        with gzip.open(path, "wb") as f:
            f.write(xml_bytes)

    def _xml_to_bytes(self, root):
        from io import BytesIO

        buf = BytesIO()
        ElementTree(root).write(buf, encoding="utf-8", xml_declaration=True)
        return buf.getvalue()

    def update_index(self):
        root = Element(
            "sitemapindex", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        )
        files = sorted(
            [f for f in os.listdir(SITEMAP_DIR) if f.startswith("products_")]
        )
        for f in files:
            sm = SubElement(root, "sitemap")
            SubElement(sm, "loc").text = f"{SITE_URL}/static/sitemaps/{f}"
            SubElement(sm, "lastmod").text = datetime.utcnow().isoformat()
        path = os.path.join(SITEMAP_DIR, "sitemap.xml.gz")
        xml_bytes = self._xml_to_bytes(root)
        with gzip.open(path, "wb") as f:
            f.write(xml_bytes)
