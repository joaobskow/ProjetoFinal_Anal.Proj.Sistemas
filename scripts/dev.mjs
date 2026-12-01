import { copyFileSync, existsSync, readFileSync } from "node:fs";
import { delimiter, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { spawn, spawnSync } from "node:child_process";

const rootDirectory = join(dirname(fileURLToPath(import.meta.url)), "..");
const backendDirectory = join(rootDirectory, "back-end");
const frontendDirectory = join(rootDirectory, "front-end");
const backendVenvDirectory = join(backendDirectory, ".venv");
const pythonExecutable =
  process.platform === "win32"
    ? join(backendVenvDirectory, "Scripts", "python.exe")
    : join(backendVenvDirectory, "bin", "python");
const pythonBinDirectory = dirname(pythonExecutable);
const npmCli = process.env.npm_execpath;

function ensureToolchain() {
  const [nodeMajor, nodeMinor] = process.versions.node.split(".").map(Number);
  const supportedNode =
    (nodeMajor === 20 && nodeMinor >= 19) ||
    (nodeMajor >= 22 && (nodeMajor > 22 || nodeMinor >= 12));
  if (!supportedNode) {
    console.error("Este projeto requer Node.js 20.19+ ou 22.12+.");
    process.exit(1);
  }
  if (!npmCli) {
    console.error("npm não foi encontrado. Instale Node.js/npm e rode `npm run dev` novamente.");
    process.exit(1);
  }

  const npmVersionResult = spawnSync(process.execPath, [npmCli, "--version"], {
    cwd: rootDirectory,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "inherit"],
  });
  const npmMajor = Number(npmVersionResult.stdout?.trim().split(".")[0]);
  if (npmVersionResult.status !== 0 || !Number.isFinite(npmMajor) || npmMajor < 10) {
    console.error("Este projeto requer npm 10 ou superior.");
    process.exit(1);
  }
}

function runNpm(args, stdio = "inherit") {
  if (!npmCli) {
    console.error("Execute este script com `npm run dev` na raiz do repositório.");
    process.exit(1);
  }

  const result = spawnSync(process.execPath, [npmCli, ...args], {
    cwd: rootDirectory,
    stdio,
  });

  if (result.error) {
    console.error(`Não foi possível executar o npm: ${result.error.message}`);
    process.exit(1);
  }

  return result.status ?? 1;
}

function runRequired(command, args, label) {
  const result = spawnSync(command, args, {
    cwd: rootDirectory,
    stdio: "inherit",
  });

  if (result.error) {
    console.error(`Não foi possível ${label}: ${result.error.message}`);
    process.exit(1);
  }
  if (result.status !== 0) {
    console.error(`Falha ao ${label}.`);
    process.exit(result.status ?? 1);
  }
}

function findSystemPython() {
  const candidates =
    process.platform === "win32"
      ? [
          { command: "py", args: ["-3"] },
          { command: "python", args: [] },
        ]
      : [
          { command: "python3", args: [] },
          { command: "python", args: [] },
        ];

  for (const candidate of candidates) {
    const result = spawnSync(
      candidate.command,
      [
        ...candidate.args,
        "-c",
        "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')",
      ],
      { cwd: rootDirectory, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] },
    );
    const version = result.stdout?.trim().split(".").map(Number);
    if (
      result.status === 0 &&
      version?.length === 2 &&
      (version[0] > 3 || (version[0] === 3 && version[1] >= 10))
    ) {
      return candidate;
    }
  }

  console.error("Python 3.10 ou superior não foi encontrado. Instale o Python e tente novamente.");
  process.exit(1);
}

function ensurePythonEnvironment() {
  if (!existsSync(pythonExecutable)) {
    const python = findSystemPython();
    console.log("Criando o ambiente virtual do back-end...");
    runRequired(
      python.command,
      [...python.args, "-m", "venv", backendVenvDirectory],
      "criar o ambiente virtual do back-end",
    );
  }

  const versionResult = spawnSync(
    pythonExecutable,
    ["-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"],
    { cwd: rootDirectory, encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] },
  );
  const version = versionResult.stdout?.trim().split(".").map(Number);
  if (
    versionResult.status !== 0 ||
    !version ||
    version[0] < 3 ||
    (version[0] === 3 && version[1] < 10)
  ) {
    console.error("O ambiente back-end/.venv precisa usar Python 3.10 ou superior.");
    process.exit(1);
  }

  const importsAvailable = spawnSync(
    pythonExecutable,
    ["-c", "import fastapi, uvicorn, psycopg, dotenv"],
    { cwd: rootDirectory, stdio: "ignore" },
  );

  if (importsAvailable.status !== 0) {
    console.log("Instalando as dependências Python do back-end...");
    runRequired(
      pythonExecutable,
      ["-m", "pip", "install", "-r", join(backendDirectory, "requirements.txt")],
      "instalar as dependências Python",
    );
  }
}

function ensureFrontendDependencies() {
  const dependenciesInstalled =
    runNpm(["ls", "--depth=0", "--prefix", frontendDirectory], "ignore") === 0;

  if (!dependenciesInstalled) {
    console.log("Instalando as dependências do front-end...");
    if (runNpm(["install", "--prefix", frontendDirectory]) !== 0) {
      console.error("Falha ao instalar as dependências do front-end.");
      process.exit(1);
    }
  }
}

function ensureEnvironmentFiles() {
  const frontendEnv = join(frontendDirectory, ".env.local");
  const frontendEnvExample = join(frontendDirectory, ".env.example");
  if (!existsSync(frontendEnv)) {
    copyFileSync(frontendEnvExample, frontendEnv);
    console.log("Criado front-end/.env.local com a configuração padrão.");
  }

  const backendEnv = join(backendDirectory, ".env");
  const backendEnvExample = join(backendDirectory, ".env.example");
  if (!existsSync(backendEnv)) {
    copyFileSync(backendEnvExample, backendEnv);
    console.log("Criado back-end/.env. Configure nele a DATABASE_URL do Neon.");
  }

  const envFile = readFileSync(backendEnv, "utf8");
  const databaseUrl = envFile.match(/^\s*(?:export\s+)?DATABASE_URL\s*=\s*(.*?)\s*$/m)?.[1];
  const configuredUrl = process.env.DATABASE_URL || databaseUrl?.replace(/^(['"])(.*)\1$/, "$2");
  if (!configuredUrl?.trim()) {
    console.error(
      "DATABASE_URL não configurada. Defina a URL do PostgreSQL Neon em back-end/.env e rode novamente.",
    );
    process.exit(1);
  }
}

function startDevelopment() {
  const env = {
    ...process.env,
    PATH: `${pythonBinDirectory}${delimiter}${process.env.PATH ?? ""}`,
  };
  const child = spawn(
    process.execPath,
    [npmCli, "--prefix", frontendDirectory, "run", "dev"],
    { cwd: rootDirectory, env, stdio: "inherit" },
  );

  child.on("error", (error) => {
    console.error(`Não foi possível iniciar o projeto: ${error.message}`);
    process.exit(1);
  });
  child.on("exit", (code, signal) => {
    if (signal) {
      process.exitCode = signal === "SIGINT" ? 130 : 143;
    } else {
      process.exitCode = code ?? 1;
    }
  });

  for (const signal of ["SIGINT", "SIGTERM"]) {
    process.on(signal, () => child.kill(signal));
  }
}

ensureToolchain();
ensurePythonEnvironment();
ensureFrontendDependencies();
ensureEnvironmentFiles();
startDevelopment();
