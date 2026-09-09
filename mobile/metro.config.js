// Monorepo : le client partagé `shared/api` est une dépendance `file:` hors de la racine du projet.
const { getDefaultConfig } = require("expo/metro-config");
const path = require("path");

const projectRoot = __dirname;
const sharedApi = path.resolve(projectRoot, "../shared/api");

const config = getDefaultConfig(projectRoot);
config.watchFolders = [...(config.watchFolders ?? []), sharedApi];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(sharedApi, "node_modules"),
];

// Metro sert le bundle web comme un script classique : une entrée ESM contenant `import.meta`
// (zustand 5 via sa condition "import") y provoque une SyntaxError et une page blanche.
// En désactivant la condition "import", les paquets retombent sur leur build CommonJS.
config.resolver.unstable_conditionNames = ["require", "react-native", "browser"];

module.exports = config;
