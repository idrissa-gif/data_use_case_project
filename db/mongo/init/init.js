// Catalog database: products have heterogeneous attributes (headphone battery life, shoe size...), hence a document store.
// product_id (P001..P030) is the link to PostgreSQL inventory.stock; no cross-store foreign key.
const catalog = db.getSiblingDB('catalog');

catalog.createCollection('products', {
  validator: { $jsonSchema: {
    bsonType: 'object',
    required: ['product_id', 'name', 'category', 'price_cents'],
    properties: {
      product_id:  { bsonType: 'string', pattern: '^P[0-9]{3}$' },
      name:        { bsonType: 'string' },
      category:    { enum: ['audio', 'shoes', 'computing', 'home', 'sport'] },
      price_cents: { bsonType: ['int', 'long'], minimum: 0 },
      attributes:  { bsonType: 'object' }
    }
  } }
});
catalog.products.createIndex({ product_id: 1 }, { unique: true });
catalog.products.createIndex({ category: 1, price_cents: 1 });
catalog.products.createIndex({ name: 'text' });

const spec = {
  audio:     (i) => ({ battery_hours: 20 + i % 30, bluetooth: '5.' + (i % 4), noise_cancelling: i % 2 === 0 }),
  shoes:     (i) => ({ size_eu: 36 + i % 10, color: ['black', 'white', 'blue'][i % 3], material: i % 2 ? 'mesh' : 'leather' }),
  computing: (i) => ({ ram_gb: [8, 16, 32][i % 3], storage_gb: [256, 512, 1024][i % 3], screen_in: 13 + i % 4 }),
  home:      (i) => ({ power_w: 600 + 100 * (i % 8), capacity_l: 1 + i % 5, warranty_years: 2 }),
  sport:     (i) => ({ weight_g: 200 + 25 * (i % 10), waterproof: i % 2 === 0 })
};
const cats = Object.keys(spec);
const docs = [];
for (let i = 1; i <= 30; i++) {
  const c = cats[i % cats.length];
  docs.push({
    product_id: 'P' + String(i).padStart(3, '0'),
    name: c.charAt(0).toUpperCase() + c.slice(1) + ' item ' + i,
    category: c,
    price_cents: NumberInt(1990 + (i * 1370) % 38000),
    attributes: spec[c](i),
    created_at: new Date()
  });
}
catalog.products.insertMany(docs);

// Least privilege: the catalog service only reads/writes its own database.
const pw = process.env.MONGO_CATALOG_PASSWORD || process.env.MONGO_INITDB_ROOT_PASSWORD;
db.getSiblingDB('catalog').createUser({ user: 'catalog_svc', pwd: pw, roles: [{ role: 'readWrite', db: 'catalog' }] });
