// Catalog database. Products come from the real-data sample (scripts/prepare_dataset.py), mounted at /seed.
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
      attributes:  { bsonType: 'object' },
      image_key:   { bsonType: 'string' }   // file name in the image store (optional)
    }
  } }
});
catalog.products.createIndex({ product_id: 1 }, { unique: true });
catalog.products.createIndex({ category: 1, price_cents: 1 });
catalog.products.createIndex({ name: 'text' });

const products = JSON.parse(require('fs').readFileSync('/seed/products.json', 'utf8')).map(p => ({
  product_id: p.product_id, name: p.name, category: p.category,
  price_cents: NumberInt(p.price_cents), attributes: p.attributes, created_at: new Date()
}));
catalog.products.insertMany(products);

// Least privilege: one user per consumer, never the root password.
//  - catalog_svc: the catalog microservice reads/writes its own database only
//  - lake_ro: the lakehouse batch ingestion only reads the catalog
function requireEnv(name) {
  const v = process.env[name];
  if (!v) { throw new Error(name + ' must be set (see .env.example)'); }
  return v;
}
catalog.createUser({ user: 'catalog_svc', pwd: requireEnv('MONGO_CATALOG_PASSWORD'), roles: [{ role: 'readWrite', db: 'catalog' }] });
catalog.createUser({ user: 'lake_ro', pwd: requireEnv('MONGO_LAKE_PASSWORD'), roles: [{ role: 'read', db: 'catalog' }] });
