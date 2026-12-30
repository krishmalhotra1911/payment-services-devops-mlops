db = db.getSiblingDB('test');
db.createUser({
  user: 'testUser',
  pwd: 'testUser',
  roles: [
    {
      role: 'readWrite',
      db: 'test'
    }
  ]
});
