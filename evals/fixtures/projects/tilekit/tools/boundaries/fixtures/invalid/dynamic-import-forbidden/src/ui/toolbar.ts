export async function label(): Promise<string> {
  const render = await import("../render/index.ts");
  return render.draw();
}
