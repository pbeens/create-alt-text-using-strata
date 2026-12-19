// Runs after every full `quarto render`: replaces ../docs with the freshly built site,
// because GitHub Pages serves the repository's docs/ folder.
// Quarto runs this with its own bundled Deno, so nothing extra needs installing.
async function copyFolder(from: string, to: string) {
  await Deno.mkdir(to, { recursive: true });
  for await (const entry of Deno.readDir(from)) {
    const source = `${from}/${entry.name}`;
    const target = `${to}/${entry.name}`;
    if (entry.isDirectory) await copyFolder(source, target);
    else await Deno.copyFile(source, target);
  }
}

if (Deno.env.get("QUARTO_PROJECT_RENDER_ALL") === "1") {
  await Deno.stat("_site/index.html"); // Stop here, leaving docs/ alone, if the build is missing.
  await Deno.remove("../docs", { recursive: true }).catch((error) => {
    if (!(error instanceof Deno.errors.NotFound)) throw error;
  });
  await copyFolder("_site", "../docs");
  console.log("Updated ../docs");
}
