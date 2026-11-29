for (const mode of ["takeout", "demo"]) {
  const target = db.getSiblingDB("pulso_" + mode);
  target.createUser({
    user: "builder_" + mode,
    pwd: process.env["MONGO_" + mode.toUpperCase() + "_PASSWORD"],
    roles: [{role: "readWrite", db: target.getName()}],
  });
}
