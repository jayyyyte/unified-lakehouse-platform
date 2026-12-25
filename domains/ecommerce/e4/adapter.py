"""How E4 changes the ecommerce source, and puts it back."""
import subprocess
import sys

from experiments import e4_adapter

EDIT = " Ships in recyclable packaging."          # true of anything, says nothing about the product


class Adapter(e4_adapter.Adapter):
    build = "+product_catalog"
    live_relation = "public.inventory"
    mismatch_sql = ("SELECT count(*) FROM iceberg.gold.product_catalog g "
                    "JOIN postgresql.public.inventory i ON g.product_id=i.product_id "
                    "JOIN postgresql.public.products p ON p.id=g.product_id "
                    "WHERE g.stock_qty IS DISTINCT FROM i.stock_qty OR g.price IS DISTINCT FROM p.price "
                    "OR g.name IS DISTINCT FROM p.name OR g.description IS DISTINCT FROM p.description "
                    "OR g.category_id IS DISTINCT FROM p.category_id")

    def __init__(self, pg=None, journal=None):
        super().__init__(pg, journal)
        self.stock = self.track("inventory", "product_id", {"stock_qty": "integer"}, "updated_at")
        self.products = self.track(
            "products", "id",
            {"name": "text", "description": "text", "category_id": "bigint", "price": "numeric"}, "updated_at")

    def labels(self):
        rows = self.pg.query_rows("SELECT p.id, c.name FROM products p JOIN categories c ON c.id=p.category_id")
        return {int(i): name for i, name in rows}

    def invalidate(self, keys):
        self.stock.set({key: {"stock_qty": 0} for key in keys})

    def adjust(self, factors):
        before = self.products.original(factors)
        self.products.set({key: {"price": round(float(before[int(key)]["price"]) * f, 2)} for key, f in factors.items()})

    def edit_text(self, keys):
        before = self.products.original(keys)
        self.products.set({key: {"description": before[int(key)]["description"] + EDIT} for key in keys})

    def rewrite(self, keys, rng):
        labels = self.labels()
        partner = e4_adapter.exchange(keys, labels, rng)
        before = self.products.original(partner)
        self.products.set({i: {c: before[j][c] for c in ("name", "description", "category_id")}
                           for i, j in partner.items()})
        return {i: labels[j] for i, j in partner.items()}

    def traffic(self, seconds):
        """The regular load generator. Its writes are ordinary orders and are not undone."""
        subprocess.run([sys.executable, "-m", "tools.loadgen.run", "start", "--rate", "25", "--duration", str(seconds)],
                       cwd=e4_adapter.ROOT, check=True, stdout=subprocess.DEVNULL)
