for (const mode of ["demo", "takeout"]) {
  const target = db.getSiblingDB("portfolio_" + mode);
  for (const [role, permission] of [["loader", "readWrite"], ["reader", "read"]]) {
    target.createUser({
      user: role + "_" + mode,
      pwd: process.env["DB_" + mode.toUpperCase() + "_" + role.toUpperCase()],
      roles: [{role: permission, db: target.getName()}],
    });
  }
}
