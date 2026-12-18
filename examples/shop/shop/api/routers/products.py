"""What the shop sells."""

from fastapi import APIRouter

from shop.api.schemas import ProductOut
from shop.orders.catalog import PRODUCTS

router = APIRouter(prefix="/products", tags=["products"])


@router.get("")
def list_products() -> list[ProductOut]:
    return [ProductOut(sku=p.sku, name=p.name, price=p.price) for p in PRODUCTS.values()]
