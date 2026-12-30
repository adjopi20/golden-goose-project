# Analisis hasil run

Baca AGENTS, pertanyaan pengguna, BRIEF terkait bila perlu dan analysis.json
run yang ditunjuk. Gunakan research_results.py existing, tanpa runner baru.

python -m model_development.research_results --read-analysis RUN --summary --compact --limit 20
python -m model_development.research_results --read-analysis RUN --summary --columns total_r,expectancy_r,max_drawdown_r --limit 10
python -m model_development.research_results --read-analysis RUN --parameter max_fee_r --comparison activation --compact

Gunakan summary, parameter_effects dan period_metrics sesuai pertanyaan.
Identitas run/job/configuration/portfolio/instrument tetap disertakan bila ada.
Jangan campur fase, unit P&L atau akun, jangan menyamakan aktivasi dengan nilai.
Laporkan sampel, matching, uncertainty, multiple testing/selection dan stabilitas
bila relevan. Signifikansi bukan sebab-akibat atau jaminan performa ke depan.
Jika analysis hilang/stale, jelaskan dan gunakan --analyze-run pada hasil tersimpan
ketika diminta, tanpa replay pasar. Jangan langsung membaca seluruh ledger.
Untuk single trade, filter identitas account dan kolom/row sebelum output.

Kesimpulan penting dicatat sekali pada iterasi/dokumen strategi existing dengan
run/configuration/evidence dan pertanyaan berikutnya; BRIEF hanya pointer aktif.
Analisis tidak memilih checkpoint atau mempromosikan model tanpa keputusan user.
