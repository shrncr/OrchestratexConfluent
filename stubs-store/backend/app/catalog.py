"""Fictional catalog, volume pricing tiers and demo business accounts.

Everything here is invented: brand names, product lines, companies, people.
Email domains use the reserved .example TLD.
"""
from __future__ import annotations

# --------------------------------------------------------------------------
# Volume pricing tiers (per category). A tier applies to the quantity of a
# single cart line. Discount is a fraction off list price.
# --------------------------------------------------------------------------
TIERS: dict[str, list[dict]] = {
    "hardware": [
        {"min_qty": 1, "max_qty": 4, "discount": 0.00, "label": "1-4 units"},
        {"min_qty": 5, "max_qty": 9, "discount": 0.04, "label": "5-9 units"},
        {"min_qty": 10, "max_qty": 24, "discount": 0.08, "label": "10-24 units"},
        {"min_qty": 25, "max_qty": None, "discount": 0.12, "label": "25+ units"},
    ],
    "fleet": [
        {"min_qty": 1, "max_qty": 1, "discount": 0.00, "label": "1 bundle"},
        {"min_qty": 2, "max_qty": 3, "discount": 0.05, "label": "2-3 bundles"},
        {"min_qty": 4, "max_qty": None, "discount": 0.09, "label": "4+ bundles"},
    ],
    "services": [
        {"min_qty": 1, "max_qty": 9, "discount": 0.00, "label": "1-9 plans"},
        {"min_qty": 10, "max_qty": 49, "discount": 0.10, "label": "10-49 plans"},
        {"min_qty": 50, "max_qty": None, "discount": 0.15, "label": "50+ plans"},
    ],
}

CATEGORIES: list[dict] = [
    {"id": "Rack Servers", "slug": "servers", "tier_group": "hardware",
     "blurb": "For virtual machine hosts and database servers."},
    {"id": "Storage Arrays", "slug": "storage", "tier_group": "hardware",
     "blurb": "Hybrid and all-flash arrays with snapshots and replication built in."},
    {"id": "Network Switches", "slug": "networking", "tier_group": "hardware",
     "blurb": "Managed access and aggregation switching for campus and data center."},
    {"id": "Laptop Fleet Bundles", "slug": "laptops", "tier_group": "fleet",
     "blurb": "Pre-imaged business laptops shipped in fleet bundles, ready to deploy."},
    {"id": "GPU Workstations", "slug": "workstations", "tier_group": "hardware",
     "blurb": "Tower workstations with professional GPUs for rendering and model training."},
    {"id": "Support & Warranty", "slug": "support", "tier_group": "services",
     "blurb": "Annual support plans with guaranteed response times."},
]
_CATEGORY_BY_ID = {c["id"]: c for c in CATEGORIES}

PRODUCTS: list[dict] = [
    # Rack servers ($9k - $38k)
    {
        "id": "srv-ks1", "name": "Keystone 1U Compute Server", "category": "Rack Servers",
        "price": 9850, "lead_time": "Ships in 5 business days",
        "summary": "Single-socket 1U server for branch offices and small web clusters.",
        "specs": {"Form factor": "1U rack", "Processor": "1x 24-core, 2.8 GHz", "Memory": "128 GB DDR5 (max 1 TB)",
                  "Storage": "4x 1.92 TB NVMe", "Networking": "2x 25 GbE", "Power": "Redundant 800 W", "Warranty": "3-year next business day"},
    },
    {
        "id": "srv-ks2", "name": "Keystone 2U Dual-Socket Server", "category": "Rack Servers",
        "price": 20900, "lead_time": "Ships in 7 business days",
        "summary": "Sized for virtualization hosts and transactional databases.",
        "specs": {"Form factor": "2U rack", "Processor": "2x 32-core, 3.0 GHz", "Memory": "512 GB DDR5 (max 4 TB)",
                  "Storage": "8x 3.84 TB NVMe", "Networking": "4x 25 GbE", "Power": "Redundant 1400 W", "Warranty": "3-year next business day"},
    },
    {
        "id": "srv-ks4", "name": "Keystone 4U High-Density Server", "category": "Rack Servers",
        "price": 37400, "lead_time": "Ships in 10 business days",
        "summary": "Four-socket, high-memory server for in-memory analytics and large consolidation projects.",
        "specs": {"Form factor": "4U rack", "Processor": "4x 32-core, 2.9 GHz", "Memory": "2 TB DDR5 (max 12 TB)",
                  "Storage": "12x 7.68 TB NVMe", "Networking": "2x 100 GbE + 4x 25 GbE", "Power": "Redundant 2400 W", "Warranty": "3-year 4-hour onsite"},
    },
    # Storage arrays ($22k - $85k)
    {
        "id": "sto-vlh", "name": "Vaultline Hybrid Storage Array", "category": "Storage Arrays",
        "price": 22600, "lead_time": "Ships in 10 business days",
        "summary": "Hybrid array with an SSD read cache, for file shares and backup targets.",
        "specs": {"Raw capacity": "192 TB (24x 8 TB HDD + 4x 3.84 TB SSD cache)", "Controllers": "Dual active/active",
                  "Protocols": "iSCSI, NFS, SMB", "Host ports": "4x 25 GbE", "Data services": "Snapshots, thin provisioning, async replication",
                  "Form factor": "4U", "Warranty": "3-year next business day"},
    },
    {
        "id": "sto-vlf", "name": "Vaultline All-Flash Storage Array", "category": "Storage Arrays",
        "price": 84500, "lead_time": "Ships in 15 business days",
        "summary": "End-to-end NVMe array for latency-sensitive databases and VDI at scale.",
        "specs": {"Raw capacity": "184 TB (24x 7.68 TB NVMe)", "Effective capacity": "Up to 550 TB with data reduction",
                  "Controllers": "Dual active/active", "Protocols": "NVMe/TCP, iSCSI, FC 32G", "Data services": "Inline dedupe and compression, sync replication",
                  "Form factor": "2U", "Warranty": "3-year 4-hour onsite"},
    },
    # Network switches ($3k - $18k)
    {
        "id": "net-tw24", "name": "Tidewire 24-Port Access Switch", "category": "Network Switches",
        "price": 3150, "lead_time": "Ships in 2 business days",
        "summary": "Managed Layer 2+ access switch with PoE+ for desk phones and wireless access points.",
        "specs": {"Ports": "24x 1 GbE PoE+ + 4x 10 GbE SFP+ uplinks", "PoE budget": "370 W", "Switching capacity": "128 Gbps",
                  "Management": "Web UI, CLI, cloud dashboard", "Form factor": "1U", "Warranty": "Limited lifetime"},
    },
    {
        "id": "net-tw48", "name": "Tidewire 48-Port Aggregation Switch", "category": "Network Switches",
        "price": 17800, "lead_time": "Ships in 5 business days",
        "summary": "Layer 3 aggregation switch for data center top-of-rack and campus cores.",
        "specs": {"Ports": "48x 25 GbE SFP28 + 6x 100 GbE QSFP28", "Switching capacity": "3.6 Tbps",
                  "Routing": "OSPF, BGP, VXLAN/EVPN", "Power": "Redundant hot-swap", "Form factor": "1U", "Warranty": "5-year advance replacement"},
    },
    # Laptop fleet bundles ($28k - $95k)
    {
        "id": "lap-rb25", "name": "Roambook 14 Fleet Bundle (25 units)", "category": "Laptop Fleet Bundles",
        "price": 28500, "lead_time": "Ships in 7 business days",
        "summary": "25 lightweight 14-inch business laptops, pre-imaged and asset-tagged.",
        "specs": {"Units": "25", "Display": '14" 1920x1200 anti-glare', "Processor": "10-core mobile, vPro-class",
                  "Memory": "16 GB", "Storage": "512 GB NVMe", "Imaging": "Your golden image + asset tags", "Warranty": "3-year depot, per unit"},
    },
    {
        "id": "lap-rb50", "name": "Roambook 16 Pro Fleet Bundle (50 units)", "category": "Laptop Fleet Bundles",
        "price": 94000, "lead_time": "Ships in 10 business days",
        "summary": "50 performance 16-inch laptops for engineering and analyst teams, with docking stations.",
        "specs": {"Units": "50 (+ 50 USB-C docks)", "Display": '16" 2560x1600', "Processor": "14-core mobile, vPro-class",
                  "Memory": "32 GB", "Storage": "1 TB NVMe", "Imaging": "Your golden image + zero-touch enrollment", "Warranty": "3-year onsite, per unit"},
    },
    # GPU workstations ($14k - $32k)
    {
        "id": "gpu-fg1", "name": "Forge Creator Workstation (1 GPU)", "category": "GPU Workstations",
        "price": 14300, "lead_time": "Ships in 7 business days",
        "summary": "Single-GPU tower for CAD and video editing.",
        "specs": {"GPU": "1x 48 GB professional GPU", "Processor": "24-core, 4.2 GHz boost", "Memory": "128 GB ECC",
                  "Storage": "2x 4 TB NVMe", "Form factor": "Tower", "Warranty": "3-year onsite"},
    },
    {
        "id": "gpu-fg4", "name": "Forge Compute Workstation (4 GPU)", "category": "GPU Workstations",
        "price": 31900, "lead_time": "Ships in 12 business days",
        "summary": "Quad-GPU deskside system for model training and simulation without a data center.",
        "specs": {"GPU": "4x 24 GB compute GPU", "Processor": "32-core, 4.0 GHz boost", "Memory": "256 GB ECC",
                  "Storage": "4x 4 TB NVMe", "Cooling": "Liquid-cooled CPU, blower GPUs", "Form factor": "Tower / 5U rackable", "Warranty": "3-year onsite"},
    },
    # Support & warranty ($2k - $12k per year)
    {
        "id": "svc-care", "name": "StubsCare Business Support (1 year)", "category": "Support & Warranty",
        "price": 3200, "lead_time": "Activated on order", "per_year": True,
        "summary": "Next-business-day parts and 8x5 phone support for one system or switch stack.",
        "specs": {"Coverage": "1 system or switch stack", "Hours": "8x5 phone and portal", "Response": "Next business day",
                  "Parts": "Advance replacement", "Term": "12 months"},
    },
    {
        "id": "svc-mc", "name": "StubsCare Mission-Critical (1 year)", "category": "Support & Warranty",
        "price": 11800, "lead_time": "Activated on order", "per_year": True,
        "summary": "24x7 support with 4-hour onsite response and a named technical account manager.",
        "specs": {"Coverage": "Up to 10 systems", "Hours": "24x7x365", "Response": "4-hour onsite",
                  "Extras": "Named TAM, quarterly health checks", "Term": "12 months"},
    },
]
_PRODUCT_BY_ID = {p["id"]: p for p in PRODUCTS}

# --------------------------------------------------------------------------
# Demo business accounts ("Sign in as" picker)
# --------------------------------------------------------------------------
ACCOUNTS: list[dict] = [
    {
        "account_id": "ACC-10021", "company_name": "Halvorsen Freight Systems",
        "contact_name": "Priya Raman", "contact_email": "priya.raman@halvorsenfreight.example",
        "industry": "Logistics & Transportation", "account_tier": "Strategic", "assigned_rep": "Dana Whitlock",
    },
    {
        "account_id": "ACC-10034", "company_name": "Brightwater Regional Health",
        "contact_name": "Marcus Oyelaran", "contact_email": "m.oyelaran@brightwaterhealth.example",
        "industry": "Healthcare", "account_tier": "Strategic", "assigned_rep": "Dana Whitlock",
    },
    {
        "account_id": "ACC-10058", "company_name": "Copperline Credit Union",
        "contact_name": "Elena Sokolova", "contact_email": "esokolova@copperlinecu.example",
        "industry": "Financial Services", "account_tier": "Growth", "assigned_rep": "Theo Barrington",
    },
    {
        "account_id": "ACC-10077", "company_name": "Meridian Ridge School District",
        "contact_name": "Jamal Whitaker", "contact_email": "jwhitaker@meridianridge-sd.example",
        "industry": "Education", "account_tier": "Growth", "assigned_rep": "Theo Barrington",
    },
    {
        "account_id": "ACC-10093", "company_name": "Pellham Tool & Die",
        "contact_name": "Rosa Delgado", "contact_email": "rosa@pellhamtool.example",
        "industry": "Manufacturing", "account_tier": "Standard", "assigned_rep": "Imani Castellanos",
    },
]
_ACCOUNT_BY_ID = {a["account_id"]: a for a in ACCOUNTS}


def get_product(product_id: str) -> dict | None:
    return _PRODUCT_BY_ID.get(product_id)


def get_account(account_id: str | None) -> dict | None:
    return _ACCOUNT_BY_ID.get(account_id) if account_id else None


def tiers_for(product: dict) -> list[dict]:
    return TIERS[_CATEGORY_BY_ID[product["category"]]["tier_group"]]


def unit_price(product: dict, quantity: int) -> float:
    """List price less the volume discount for this line quantity, rounded to whole dollars."""
    discount = 0.0
    for tier in tiers_for(product):
        if quantity >= tier["min_qty"]:
            discount = tier["discount"]
    return float(round(product["price"] * (1 - discount)))


def product_payload(product: dict) -> dict:
    """Product as returned to the frontend, with computed tier prices."""
    tiers = [
        {**t, "unit_price": unit_price(product, t["min_qty"])}
        for t in tiers_for(product)
    ]
    return {**product, "per_year": product.get("per_year", False), "tiers": tiers}
