// Runs PokéChespin's Max Battle type rankings (pokechespin.net/dynamax/rankings/types) off the page and prints
// JSON to stdout. "ideal": Max Pokémon out today; "future": plus upcoming Gigantamax (the page's "showAllGmax";
// its defender list never adds them). Per type, three full lists of [PokeBattler id, score]: attack_vs (Max Move
// damage vs a boss of that type), attack_of (damage from a Max Move of that type vs a neutral boss), defend_vs (bulk
// vs that type, the page's default order). Same settings the page opens with: level 40 hundo, Max Move level 3,
// weather "EXTREME", no D-Cannon.
// Copies on stdin (a JSON list of {id, pb, level, ivs: [atk, def, sta]}) also get "scores": per copy, per type, the
// same three scores at its own level and IVs, with the move the list gave its species (best moves assumed).
// Every list row is scored again here at level 40 hundo and must match PokéChespin's own score, so a change upstream
// stops the run instead of scoring copies wrong. Started by maxrank.py with the import map it writes.
const store: Record<string, string> = {};
// Deno has its own localStorage (kept on disk), and a plain assignment doesn't replace it.
Object.defineProperty(globalThis, "localStorage", {
  configurable: true,
  value: {
    getItem: (k: string) => (k in store ? store[k] : null),
    setItem: (k: string, v: string) => { store[k] = String(v); },
    removeItem: (k: string) => { delete store[k]; },
  },
});
const { PoGoAPI } = await import("pokechespin/lib/PoGoAPI.ts");
const { Calculator } = await import("pokechespin/lib/calculations.ts");

const copies: any[] = Deno.args.includes("--score") ? JSON.parse(await new Response(Deno.stdin.readable).text()) : [];
const pokemonList = await PoGoAPI.getAllPokemonPB();
const allMoves = await PoGoAPI.getAllMovesPB();
PoGoAPI.customMoveFixer(pokemonList, allMoves);
const dmax = await PoGoAPI.getAvailableMaxPokemonPB();
const types = await PoGoAPI.getTypes();
const TYPES = ["NORMAL", "FIRE", "WATER", "GRASS", "ELECTRIC", "ICE", "FIGHTING", "POISON", "GROUND", "FLYING",
  "PSYCHIC", "BUG", "ROCK", "GHOST", "DRAGON", "DARK", "STEEL", "FAIRY"];
const W = "EXTREME";
const MODE = "raid-t5-dmax";
const HUNDO = [40, 15, 15, 15];
const bossStats = PoGoAPI.convertStats([40, 15, 15, 15], MODE, "REGICE");
const boss = (type: string) => ({ pokemonId: "DUMMY", type, stats: { baseAttack: 180, baseDefense: 180, baseStamina: 180 } });

// the attacker functions' own getDamage call, with any level and IVs
const damage = (row: any, type: string, stat: number[]) =>
  PoGoAPI.getDamage(row.pokemon, boss(type), row.maxMove, types, stat, [...bossStats], [W, false, false, 0],
    [W, false, false, 0], MODE, PoGoAPI.getDefenseMultiplier(MODE), 1);
const bulk = (pokemon: any, type: string, stat: number[]) => PoGoAPI.GetBulk(pokemon, stat, types, type, 0);

const rows: Record<string, Record<string, Record<string, any>>> = {};  // type -> list -> pb id -> row (future set)
let bad = 0;
function lists(future: boolean): Record<string, any> {
  store["showAllGmax"] = future ? "true" : "false";
  const out: Record<string, any> = {};
  for (const t of TYPES) {
    const ty = "POKEMON_TYPE_" + t;
    const vs = PoGoAPI.GetBestAttackersDynamaxType(ty, pokemonList, dmax, allMoves, types, W, false);
    const of = PoGoAPI.GetBestAttackersDynamaxTypeSpecific(ty, pokemonList, dmax, allMoves, types, W, false);
    const def = PoGoAPI.getBestDefendersDynamaxType(ty, pokemonList, dmax, allMoves, types, W, false);
    def.sort((a: any, b: any) => bulk(b.pokemon, ty, HUNDO) - bulk(a.pokemon, ty, HUNDO));
    for (const [name, list, bossType] of [["attack_vs", vs, ty], ["attack_of", of, "POKEMON_TYPE_BIRD"]] as const) {
      for (const r of list) {
        if (Math.abs(damage(r, bossType, HUNDO) - r.damage) > 1e-6) {
          bad++;
          console.error(`score mismatch: ${t} ${name} ${r.pokemon.pokemonId}`);
        }
      }
    }
    if (future) {
      rows[t] = { attack_vs: {}, attack_of: {}, defend_vs: {} };
      for (const r of vs) rows[t].attack_vs[r.pokemon.pokemonId] = r;
      for (const r of of) rows[t].attack_of[r.pokemon.pokemonId] = r;
      for (const r of def) rows[t].defend_vs[r.pokemon.pokemonId] = r;
    }
    out[t] = {
      attack_vs: vs.map((a: any) => [a.pokemon.pokemonId, a.damage]),
      attack_of: of.map((a: any) => [a.pokemon.pokemonId, a.damage]),
      defend_vs: def.map((a: any) => [a.pokemon.pokemonId, bulk(a.pokemon, ty, HUNDO)]),
    };
  }
  return out;
}

const ideal = lists(false);
const future = lists(true);
if (bad) {
  console.error(`${bad} rows: PokéChespin's damage call changed; fix rank.ts`);
  Deno.exit(2);
}
const scores: Record<string, any> = {};
for (const c of copies) {
  const stat = [c.level, c.ivs[0], c.ivs[1], c.ivs[2]];
  const s: Record<string, any> = {};
  for (const t of TYPES) {
    const ty = "POKEMON_TYPE_" + t;
    const vs = rows[t].attack_vs[c.pb], of = rows[t].attack_of[c.pb], def = rows[t].defend_vs[c.pb];
    s[t] = {
      attack_vs: vs ? damage(vs, ty, stat) : null,
      attack_of: of ? damage(of, "POKEMON_TYPE_BIRD", stat) : null,
      defend_vs: def ? bulk(def.pokemon, ty, stat) : null,
    };
  }
  scores[c.id] = s;
}
console.log(JSON.stringify({
  version: PoGoAPI.getVersion(), upcoming: Calculator.UpcomingGMaxPokemon, dynamax: Calculator.DynamaxPokemon,
  ideal, future, scores,
}));
