import random

from celery import shared_task
from faker import Faker

from django.utils.text import slugify
from products.models import Product

fake = Faker()


@shared_task
def generate_products(batch_size=10000, total=100000):
    created = 0
    while created < total:
        batch = []
        for _ in range(batch_size):
            title = fake.sentence(nb_words=4)
            batch.append(
                Product(
                    title=title,
                    slug=slugify(title) + "-" + fake.uuid4()[:8],
                    image=f"https://picsum.photos/seed/{random.randint(1, 999999)}/600/400",
                )
            )
        Product.objects.bulk_create(batch, ignore_conflicts=True)
        created += batch_size

    return f"Created {created} products"
