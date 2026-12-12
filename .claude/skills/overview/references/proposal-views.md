# 提案工作文件里的表

双方法提案的工作文件不手写逐条的表，数据在 CSV 里，md 里放由 `.claude/scripts/csv_view.py` 生成的汇总表，并用相对链接指到 CSV（如 `[placement.csv](placement.csv)`）。用时把 `{提案目录}` 换成本轮目录（如 `.claude/staging/overview-proposal/2026-11-28-全量归组`），`{方法}` 换成 `deductive` 或 `inductive`。哪份文件用哪段，见 `.claude/skills/overview/references/proposal-team.md`「工作文件」。

表是生成那一刻的快照。CSV 改了就重新运行命令、把表换掉，不手改表里的数字。

## 轨道去向清单

放在 `deductive.md`、`inductive.md` 的第 4 节。

各领域或团的条数和合计：

```text
python -X utf8 .claude/scripts/csv_view.py {提案目录}/{方法}.csv --count 候选
```

拿不准的条目（`理由` 一列非空的）：

```text
python -X utf8 .claude/scripts/csv_view.py {提案目录}/{方法}.csv --where 理由
```

## 逐条比对

放在 `disputes.md` 第 3 节。

```text
python -X utf8 .claude/scripts/csv_view.py {提案目录}/compare.csv --where 对应=不一致 --cols 断言 演绎 归纳 终稿
```

## 终稿

放在 `proposal.md` 领域一览的表下面。各候选的成员数，末行的合计就是断言总数，用来对账：

```text
python -X utf8 .claude/scripts/csv_view.py {提案目录}/placement.csv --count 候选
```
