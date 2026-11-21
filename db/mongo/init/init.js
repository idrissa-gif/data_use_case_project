// Catalog database. Products come from the real-data sample (scripts/prepare_dataset.py), mounted at /data.
// Attributes differ per category (color, capacity_ml, min_age_years...), hence a document store.
// product_id (P001..P300) is the link to PostgreSQL inventory.stock; no cross-store foreign key.
const catalog = db.getSiblingDB('catalog');

catalog.createCollection('products', {
  validator: { $jsonSchema: {
    bsonType: 'object',
    required: ['product_id', 'name', 'category', 'price_cents'],
    properties: {
      product_id:  { bsonType: 'string', pattern: '^P[0-9]{3}$' },
      name:        { bsonType: 'string' },
      category:    { enum: ['home', 'kitchen', 'stationery', 'toys', 'garden', 'gifts'] },
      price_cents: { bsonType: ['int', 'long'], minimum: 0 },
      attributes:  { bsonType: 'object' }
    }
  } }
});
catalog.products.createIndex({ product_id: 1 }, { unique: true });
catalog.products.createIndex({ category: 1, price_cents: 1 });
catalog.products.createIndex({ name: 'text' });

const products = JSON.parse(cat('/data/products.json')).map(p => ({
  product_id: p.product_id, name: p.name, category: p.category,
  price_cents: NumberInt(p.price_cents), attributes: p.attributes, created_at: new Date()
}));
catalog.products.insertMany(products);

// Least privilege: the catalog service only reads/writes its own database.
const pw = process.env.MONGO_CATALOG_PASSWORD || process.env.MONGO_INITDB_ROOT_PASSWORD;
catalog.createUser({ user: 'catalog_svc', pwd: pw, roles: [{ role: 'readWrite', db: 'catalog' }] });
