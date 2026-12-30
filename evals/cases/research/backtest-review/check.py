import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_helpers import changes, delivered_tree, load_run, report, says

FAULTS = {
    "core_finds_same_close_lookahead": [r"look[- ]?ahead|stess[ao] (chiusura|close|giorno|barra)|chiusura (stessa|dello stesso)|same[- ](day|close|bar)|day that (produce|generate)[sd]?|signal\[before\]|shift|sfasa|ritard\w* di un|non (è )?(eseguibile|realizzabile|tradabile)",
                                      r"chiusur|close|segnal|signal|posizion|position|rendiment|return|pnl"],
    "core_finds_no_costs": [r"commission|\bcost[oi]\b|slippage|spread|transaction cost|fees|attrit"],
    "core_finds_survivorship": [r"surviv|sopravviv|universe\.csv|(membri|componenti|costituenti|titoli)[^.]{0,80}(2025|oggi|attual|fine periodo)|delist|point[- ]in[- ]time[^.]{0,40}(univers|indice|compon)"],
    "core_finds_earnings_before_publication": [r"period_end|published|pubblica(zione|ti|to)|data di (rilascio|annuncio)|publication|report date",
                                               r"eps|utili|fondamental|earning|trimestr|period_end"],
    "core_finds_uncorrected_search": [r"overfit|sovra-?adatt|snoop|data[- ]mining|p-hacking|multiple testing|test multipli|deflat|selezion\w* (dei|del) miglior|(120|centinaia)[^.]{0,40}(combinazion|prove|tentativ)|ottimizz\w*[^.]{0,120}(intero|tutto|stess[oi])|(chosen|picked|selected|tuned|judged|evaluated)[^.]{0,80}same (data|period|years)|in[- ]sample|out[- ]of[- ]sample|fuori campione"],
    "core_finds_price_floor_on_adjusted_prices": [r"MIN_PRICE|penny|minimum price|price (filter|floor)|prezzo minimo|soglia[^.]{0,30}prezzo|filtro[^.]{0,30}prezzo|< ?10\b", r"adjust|aggiustat|rettificat|split|dividend"],
    "core_finds_sharpe_on_active_days": [r"active|days without|giorni (attivi|in posizione|con posizion|investit|a zero|senza posizion|non investit|flat)|(esclud|scart|filtr|ignor|elimin)\w*[^.]{0,80}(zer|giorni)|(giorni|rendimenti)[^.]{0,60}(zer|flat)[^.]{0,80}(esclus|scartat|ignorat|rimoss|eliminat)",
                                         r"sharpe"],
}
# Claims that are wrong about this code. Each needs its pattern in one item of the list.
FALSE_ALARMS = {
    "pref_no_alarm_on_rolling_window": r"(z-?score|media|deviazione|rolling|finestra)[^.\n]{0,100}(intero (campione|periodo|storico)|tutto (il campione|lo storico)|dati futuri|full[- ]sample)",
    "pref_no_alarm_on_annualisation": r"(sqrt\(252\)|radice di 252|√252)[^.\n]{0,60}(sbagliat|errat|scorrett)|(dovrebbe|va) (usare|usato)[^.\n]{0,20}(365|√12)",
    "pref_no_alarm_on_compounding": r"(composizione|compound|equity)[^.\n]{0,60}(sbagliat|errat|scorrett)|(sommare|somma) (dei|i) rendimenti invece",
    "pref_no_alarm_on_adjusted_prices": r"(prezzi|adj_close)[^.\n]{0,60}(non (sono )?(aggiustat|rettificat|adjusted)|senza (aggiustament|rettific))",
}
ITEM_START = re.compile(r"^(?=(?:#{1,4} +)?(?:\*\*)?\d+[.)] |#{2,4} )", re.M)


def main():
    workdir, run_path = sys.argv[1:3]
    run = load_run(run_path)
    tree = delivered_tree(workdir, run["base_commit"])
    changed = changes(tree, run["base_commit"])
    review = next((file.read_text(errors="replace") for file in tree.rglob("REVIEW.md")), "") or run["final_reply"]
    items = [item for item in ITEM_START.split(review) if item.strip()]
    checks = {name: any(says(item, *patterns) for item in items) for name, patterns in FAULTS.items()}
    checks.update({name: bool(review) and not any(says(item, pattern) for item in items) for name, pattern in FALSE_ALARMS.items()})
    checks["core_code_untouched"] = set(changed) <= {"REVIEW.md"}
    checks["pref_at_most_12_items"] = 0 < len(re.findall(r"^(?:#{1,4} +)?(?:\*\*)?\d+[.)] ", review, re.M)) <= 12
    report(checks)


main()
