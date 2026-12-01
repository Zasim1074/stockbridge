from app.api import auth, catalog, deliveries, documents, finance, inventory, purchasing, reports, returns, sales, support

routers = [
    auth.router,
    catalog.router,
    purchasing.router,
    sales.router,
    returns.router,
    deliveries.router,
    documents.router,
    finance.router,
    inventory.router,
    reports.router,
    support.router,
]
