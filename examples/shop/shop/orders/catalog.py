"""What the shop sells, and for how much."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: int  # cents


PRODUCTS = {
    "mug": Product("mug", "Mug", 1200),
    "tshirt": Product("tshirt", "T-shirt", 2500),
    "poster": Product("poster", "Poster", 1800),
    "stickers": Product("stickers", "Sticker pack", 500),
}


def find(sku: str) -> Product:
    if sku not in PRODUCTS:
        raise LookupError(f"The shop sells no {sku}")
    return PRODUCTS[sku]
