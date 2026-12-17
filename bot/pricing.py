"""Order price calculation and website deep-link helpers for GRIMART_SHOP."""

from dataclasses import dataclass
from typing import Optional, Tuple

from .config import BotConfig, GarmentOption, PrintVariantOption


@dataclass(frozen=True)
class PriceBreakdown:
    """Calculated totals for a DTF order."""

    garment: GarmentOption
    variant: PrintVariantOption
    qty: int
    custom_design: bool
    design_fee: int
    unit_raw: int
    discount_percent: int
    unit_final: int
    total: int


def get_discount_percent(config: BotConfig, qty: int) -> int:
    """Return applicable discount percentage (max of bulk tier and preorder discount)."""
    bulk_pct = 0
    for rule in sorted(config.bulk_discounts, key=lambda r: r.min_qty, reverse=True):
        if qty >= rule.min_qty:
            bulk_pct = rule.percent
            break
    preorder_pct = config.preorder_discount_percent if config.mode == "preorder" else 0
    return max(bulk_pct, preorder_pct)


def calculate_order_price(
    config: BotConfig,
    garment_id: str,
    variant_id: str,
    qty: int,
    custom_design: bool = False,
) -> PriceBreakdown:
    """Compute per-item and total pricing from the garment x variant matrix."""
    garment = config.garment_map()[garment_id]
    variant = config.variant_map()[variant_id]
    safe_qty = max(1, min(500, int(qty)))
    base_price = garment.prices[variant_id]
    design_fee = garment.custom_design_fee if custom_design else 0
    unit_raw = base_price + design_fee
    discount_pct = get_discount_percent(config, safe_qty)
    unit_final = round(unit_raw * (100 - discount_pct) / 100)
    total = unit_final * safe_qty
    return PriceBreakdown(
        garment=garment,
        variant=variant,
        qty=safe_qty,
        custom_design=custom_design,
        design_fee=design_fee,
        unit_raw=unit_raw,
        discount_percent=discount_pct,
        unit_final=unit_final,
        total=total,
    )


def parse_start_deeplink(
    config: BotConfig, payload: str
) -> Optional[Tuple[str, str, int, bool]]:
    """Parse website payload `o--<garment_id>--<variant_id>--<qty>--<0|1>`."""
    if not payload or not payload.startswith("o--"):
        return None
    parts = payload.split("--")
    if len(parts) not in (4, 5):
        return None
    garment_id = parts[1]
    variant_id = parts[2]
    raw_qty = parts[3]
    custom_flag = parts[4] if len(parts) == 5 else "0"

    g_map = config.garment_map()
    if garment_id not in g_map or variant_id not in g_map[garment_id].prices:
        return None
    try:
        qty = max(1, min(500, int(raw_qty)))
    except ValueError:
        return None
    return garment_id, variant_id, qty, custom_flag == "1"
