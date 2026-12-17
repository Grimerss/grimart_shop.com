"""Configuration loader for the GRIMART_SHOP Telegram bot."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Dict, List


@dataclass(frozen=True)
class GarmentOption:
    """Garment item with exact price matrix by print variant ID."""

    id: str
    name: str
    custom_design_fee: int
    prices: Dict[str, int]


@dataclass(frozen=True)
class PrintVariantOption:
    """DTF print format and sides option."""

    id: str
    name: str


@dataclass(frozen=True)
class DiscountRule:
    """Bulk quantity discount rule."""

    min_qty: int
    percent: int


@dataclass(frozen=True)
class BotConfig:
    """Runtime configuration combining environment variables and shop_config.json."""

    bot_token: str
    admin_chat_ids: List[int]
    brand_name: str
    city: str
    currency: str
    mode: str
    preorder_discount_percent: int
    instagram_handle: str
    instagram_url: str
    manager_username: str
    site_url: str
    db_path: Path
    garments: List[GarmentOption]
    print_variants: List[PrintVariantOption]
    bulk_discounts: List[DiscountRule]

    def garment_map(self) -> Dict[str, GarmentOption]:
        return {g.id: g for g in self.garments}

    def variant_map(self) -> Dict[str, PrintVariantOption]:
        return {v.id: v for v in self.print_variants}


def load_dotenv(env_path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file without overwriting existing env vars."""
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _parse_admin_ids(raw: str) -> List[int]:
    ids: List[int] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        try:
            ids.append(int(cleaned))
        except ValueError:
            continue
    return ids


def load_config(base_dir: Path = None) -> BotConfig:
    """Load bot and shop settings from the bot directory."""
    root = base_dir or Path(__file__).resolve().parent
    load_dotenv(root / ".env")

    shop_path = root / "shop_config.json"
    raw = json.loads(shop_path.read_text(encoding="utf-8"))

    garments = [
        GarmentOption(
            id=item["id"],
            name=item["name"],
            custom_design_fee=int(item.get("custom_design_fee", 0)),
            prices={k: int(v) for k, v in item["prices"].items()},
        )
        for item in raw["garments"]
    ]
    variants = [
        PrintVariantOption(id=item["id"], name=item["name"])
        for item in raw["print_variants"]
    ]
    discounts = sorted(
        [
            DiscountRule(min_qty=int(rule["min_qty"]), percent=int(rule["percent"]))
            for rule in raw.get("bulk_discounts", [])
        ],
        key=lambda r: r.min_qty,
        reverse=True,
    )

    db_env = os.environ.get("SHOP_DB_PATH", "").strip()
    db_path = Path(db_env) if db_env else (root / "shop.db")

    return BotConfig(
        bot_token=os.environ.get("BOT_TOKEN", "").strip(),
        admin_chat_ids=_parse_admin_ids(os.environ.get("ADMIN_CHAT_ID", "")),
        brand_name=raw.get("brand_name", "GRIMART_SHOP"),
        city=raw.get("city", ""),
        currency=raw.get("currency", "₴"),
        mode=raw.get("mode", "preorder"),
        preorder_discount_percent=int(raw.get("preorder_discount_percent", 0)),
        instagram_handle=raw.get("instagram_handle", "@grimart_shop"),
        instagram_url=raw.get("instagram_url", "https://www.instagram.com/grimart_shop/"),
        manager_username=raw.get("manager_username", ""),
        site_url=raw.get("site_url", ""),
        db_path=db_path,
        garments=garments,
        print_variants=variants,
        bulk_discounts=discounts,
    )
