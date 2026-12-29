"use strict";
const assert=require("node:assert/strict");
const {parseClaude,parseGoogle,compare}=require("../scripts/verify_official_anthropic_google_prices.cjs");
const catalog=require("../data/model-pricing.json"),day="2026-11-30",a="# Pricing\nAll prices are in USD.\n## Model pricing\n| Model | Base input tokens | 5m cache writes | 1h cache writes | Cache hits and refreshes | Output tokens |\n| :---- | :---- | :---- | :---- | :---- | :---- |\n| Claude Opus 5.5 | $4 / MTok | $5 / MTok | $8 / MTok | $0.20 / MTok<sup>2</sup> | $20 / MTok |\n*<sup>2 Cache hits and refreshes on Claude Opus 5.5 and Claude Sonnet 5.5 are priced at 0.05x the base input price.</sup>*\n* **MTok:** Million tokens.\n## Cloud platform pricing\n",g="# Gemini Developer API pricing\n## Gemini 3.8 Flash  {% id=\"gemini-3.8-flash\" %}\n*`gemini-3.8-flash`*\n{% tab title=\"Standard\" %}\n{% table %}\n* Feature\n* Free Tier\n* Paid Tier, per 1M tokens in USD\n---\n* Input price\n* Free of charge\n* $0.75 through December 31, 2026.\n$1.50 starting January 1, 2027.\n---\n* Output price (including thinking tokens)\n* Free of charge\n* $3.75 through December 31, 2026.\n$7.50 starting January 1, 2027.\n---\n* Context caching price\n* Free of charge\n* $0.075 through December 31, 2026.\n$0.15 starting January 1, 2027.\n$0.50 / 1,000,000 tokens per hour (storage price) through December 31, 2026.\n$1.00 / 1,000,000 tokens per hour (storage price) starting January 1, 2027.\n{% /table %}\n{% /tab %}\n{% tab title=\"Batch\" %}\n{% table %}\n* Feature\n* Free Tier\n* Paid Tier, per 1M tokens in USD\n---\n* Input price\n* Not available\n* $0.375\n{% /table %}\n{% /tab %}\n## Gemini 3.5 Flash-Lite  {% id=\"gemini-3.5-flash-lite\" %}\n*`gemini-3.5-flash-lite`*\n{% tab title=\"Standard\" %}\n{% table %}\n* Feature\n* Free Tier\n* Paid Tier, per 1M tokens in USD\n---\n* Input price\n* Free of charge\n* $0.30 (text / image / video / audio)\n---\n* Output price (including thinking tokens)\n* Free of charge\n* $2.50\n---\n* Context caching price\n* Not available\n* $0.03\n$1.00 / 1,000,000 tokens per hour (storage price)\n{% /table %}\n{% /tab %}\n";
const find=(rows,id)=>rows.find(x=>x.model_id===id);
assert.equal(find(compare(catalog,"Anthropic",parseClaude(a),day),"claude-opus-5-5").status,"stored_values_match");
assert.equal(find(compare(catalog,"Anthropic",parseClaude(a.replace("$20 / MTok","$21 / MTok")),day),"claude-opus-5-5").status,"review_required");
assert.throws(()=>parseClaude(a.replace("All prices are in USD.","All prices are in EUR.")));
assert.throws(()=>parseClaude(a.replace("0.05x","0.1x")));
assert.equal(find(compare(catalog,"Google",parseGoogle(g,day),day),"gemini-3.8-flash").status,"stored_values_match");
assert.equal(find(compare(catalog,"Google",parseGoogle(g,day),day),"gemini-3.5-flash-lite").status,"stored_values_match");
assert.equal(parseGoogle(g,"2027-01-01").get("gemini-3.8-flash").input,"1.50");
assert.equal(parseGoogle(g,"2026-12-31").get("gemini-3.8-flash").input,"0.75");
assert.equal(parseGoogle(g.replace("starting January 1, 2027.","starting January 2, 2027."),day).get("gemini-3.8-flash").input,null);
assert.equal(parseGoogle(g.replaceAll("per 1M tokens in USD","per token in EUR"),day).size,0);
assert.equal(parseGoogle(g.replace("gemini-3.8-flash","gemini-3.8-flash-new"),day).has("gemini-3.8-flash"),false);
const before=JSON.stringify(catalog);compare(catalog,"Google",parseGoogle(g,day),day);assert.equal(JSON.stringify(catalog),before);
console.log("PASS: official Anthropic and Google price evidence, tier separation, date boundaries and read-only isolation");
const html = '# Gemini Developer API pricing\n## Gemini 3.5 Flash-Lite {#gemini-3.5-flash-lite}\n*`gemini-3.5-flash-lite`*\nStandard\n' +
  '<table><tr><th>Feature</th><th>Free Tier</th><th>Paid Tier, per 1M tokens in USD</th></tr>' +
  '<tr><td>Input price</td><td>Free of charge</td><td>$0.30 (text / image / video / audio)</td></tr>' +
  '<tr><td>Output price (including thinking tokens)</td><td>Free of charge</td><td>$2.50</td></tr>' +
  '<tr><td>Context caching price</td><td>Not available</td><td>$0.03\n$1.00 / 1,000,000 tokens per hour (storage price)</td></tr></table>\n';
assert.deepEqual(parseGoogle(html,day).get("gemini-3.5-flash-lite"), parseGoogle(g,day).get("gemini-3.5-flash-lite"));
assert.equal(parseGoogle(html.replace("Standard","Batch"),day).size,0);
assert.equal(parseGoogle(html.replace("USD","EUR"),day).size,0);
// Only an official contiguous two-period table with a reached start date
// may carry dated transition evidence into the proposed pricing review.
const priorTransitions=new Map();
parseGoogle(g,"2026-12-31",priorTransitions);
assert.equal(priorTransitions.get("gemini-3.8-flash").input,undefined);
const reachedTransitions=new Map();
const observed=parseGoogle(g,"2027-01-01",reachedTransitions);
assert.deepEqual(reachedTransitions.get("gemini-3.8-flash").input,
 {effective_from:"2027-01-01",previous_usd:"0.75",observed_usd:"1.50"});
const oldCatalog=JSON.parse(JSON.stringify(catalog));
const flash=oldCatalog.models.find(x=>x.model_id==="gemini-3.8-flash");
flash.pricing.standard=[{start:"2026-09-02",end:null,input:0.75,cached_input:0.075,output:3.75}];
const dated=find(compare(oldCatalog,"Google",observed,"2027-01-01",reachedTransitions),"gemini-3.8-flash");
assert.equal(dated.status,"review_required");
assert.deepEqual(dated.fields.find(f=>f.dimension==="input").documented_transition,
 reachedTransitions.get("gemini-3.8-flash").input);
const gap=new Map();
parseGoogle(g.replace("starting January 1, 2027.","starting January 2, 2027."),"2027-01-02",gap);
assert.equal(gap.get("gemini-3.8-flash").input,undefined);
