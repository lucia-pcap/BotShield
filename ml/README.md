# BotShield — `ml`

Documentation of the `ml/` folder, BotShield's machine-learning part. It describes how the model works, the role of each file, where the training data comes from, how the deployed model is built and evaluated, how its decisions are explained and how to use it.

---

## Contents

1. [Acronyms](#1-acronyms)
2. [Overview](#2-overview)
3. [Structure and role of each file](#3-structure-and-role-of-each-file)
4. [Training data](#4-training-data)
5. [The model](#5-the-model)
6. [Evaluation](#6-evaluation)
7. [Explainability](#7-explainability)
8. [Installation and usage](#8-installation-and-usage)
9. [Glossary](#9-glossary)

---

## 1. Acronyms

| Acronym | Full name | Meaning in this project |
|---|---|---|
| **API** | *Application Programming Interface* | Server-side service (`api/`) that loads the model and decides whether a session looks human or automated. |
| **AUC** | *Area Under the ROC Curve* | Metric between 0 and 1 that says how well the model ranks the sessions: 1 means every bot gets a higher score than every human. |
| **CAPTCHA** | *Completely Automated Public Turing test to tell Computers and Humans Apart* | Interactive test the site shows in doubtful cases (`verify` decision). |
| **CSV** | *Comma-Separated Values* | Text file with one row per session and one column per feature; the format the model is trained on. |
| **CV** | *Cross-Validation* | Repeating training and testing with different splits of the data. |
| **JSON** | *JavaScript Object Notation* | Format of the telemetry the SDK sends to the API and the model receives as input. |
| **ML** | *Machine Learning* | Statistical model trained on examples to tell human patterns from automated ones. |
| **NaN** | *Not a Number* | Empty value of a feature that could not be computed (for example, with no mouse movement). |
| **SDK** | *Software Development Kit* | JavaScript script (`collector.js`) embedded in the login page that measures how the mouse moves and how the user types. |

---

## 2. Overview

### 2.1 How BotShield works

For an overview of the system, the telemetry and BotShield's decisions, see [the main README](../README.md#how-it-works).

### 2.2 How the API uses the model

The model does not run as a separate service: the API loads `ml/artifacts/model.joblib` once at startup (`api/scoring/model.py`) and, for each `POST /v1/telemetry`, runs the SDK JSON through `hg_features` and gets a bot probability between 0 and 1. From that probability, the decision engine applies these thresholds:

| Bot probability | Decision |
|---|---|
| Fewer than 5 keys in username and password, or model not available | `abstain` |
| Below `0.3` | `allow` |
| Between `0.3` and `0.7` | `verify` (CAPTCHA) |
| `0.7` or higher | `block` |

The details of the decision engine and of the browser consistency checks are in the [API README](../api/README.md#5-decision-engine). The feature computation is explained in the [`hg_features` README](../packages/hg_features/README.md).

---

## 3. Structure and role of each file

```mermaid
flowchart TD
    SYN["Synthetic generator (synth.py)"] --> MK["Synthetic dataset (make_dataset.py)"]
    MK --> CSV["Feature CSV (datasets/)"]
    REAL["Labelled telemetry (/web/study and /web/botlab)"] --> HG["hg_features"]
    HG --> CSV
    CSV --> TR["Training (train.py)"]
    TR --> ART["Saved model (artifacts/model.joblib)"]
    ART --> API["API (scoring/model.py)"]
    ART --> PRED["Local prediction (predict.py)"]
    ART --> EXP["Session explanation (explain.py)"]
```

```text
ml/
├── README.md                   # This document
├── requirements.txt            # Libraries and exact versions (the same as the API)
├── synth.py                    # Generator of synthetic sessions in the SDK JSON format
├── make_dataset.py             # Turns the synthetic sessions into a feature CSV
├── train.py                    # Trains the model and saves it with the model card
├── predict.py                  # Loads the model and computes the bot probability of a JSON
├── explain.py                  # Explains why the model gives a session its score
├── datasets/
│   └── synthetic.csv           # 2,000 synthetic sessions (1,000 human and 1,000 bot)
└── artifacts/
    ├── model.joblib            # Deployed model (the one the API loads)
    └── model_card.json         # Human-readable model card: date, data, columns and metrics
```

### Role of each file

- **`requirements.txt`**: pins the `scikit-learn`, `pandas`, `numpy` and `joblib` versions. They must match `api/requirements.txt`, because a `.joblib` file can only be loaded with the same `scikit-learn` version it was saved with.
- **`synth.py`**: builds full sessions (keys, mouse, clicks, form and metadata) in the same JSON format SDK 1.3.0 sends. It includes three human profiles (`typist`, who types everything; `autofill`, with a password manager; and `paste`, who pastes the password) and four bot profiles (`selenium`, `js`, `puppeteer` and `humanized`).
- **`make_dataset.py`**: generates alternating human and bot sessions with `synth.py`, runs them through `hg_features` and writes one row per session to the CSV. It can also save the raw JSON files.
- **`train.py`**: reads a feature CSV, makes a stratified train/test split, prints the metrics, the decision the API would make for each class and the most important features, and finally trains the model on all the data and saves it.
- **`predict.py`**: provides `load_model()` and `score()`, the same logic the API uses, and can score JSON files or folders from the terminal.
- **`explain.py`**: breaks a session's score down into the contribution of each feature and shows the decision the API would make (see [section 7](#7-explainability)).
- **`artifacts/model.joblib`**: bundle with the model, the exact column order, the `hg_features` version it was trained with, the metrics and the typical value of each feature for humans and for bots.
- **`artifacts/model_card.json`**: human-readable summary of that bundle, without the model or any participant data.

### Scripts for real data (not included)

The scripts that work with real data are not part of this repository: they read and write the `data/` folder, which is in `.gitignore` because it holds sessions from real people. They lived on a separate `data` branch of the original project:

- **`prepare_db.py`**: turns the export of the PostgreSQL `ai_training_telemetry_events` table (made with Adminer) into `data/db.csv`, with one row per labelled session, the person or bot level, and the reasons a human session looks suspicious.
- **`collect_bots.sh`** and **`collect_forged.py`**: run the `botlab` bots against the local site and API until there is a fixed number of sessions per level. The second script handles the browserless bots (`L0b`, `L4a` and `L4b`), which never load the page.
- **`split_dataset.py`**: splits the local sessions into `data/train.csv` (training levels) and `data/holdout.csv` (held-out levels `L3b` and `L4b`).
- **`calibrate.py`**: tunes the synthetic generator parameters to resemble the real humans.
- **`cv_compare.py`**: runs the per-person cross-validation, compares different data configurations, and trains and saves the chosen one.

---

## 4. Training data

### 4.1 Labelling

Each training session is labelled by the server according to the door it came through, never trusting what the browser says:

| Entry door | Cookie | Label |
|---|---|---|
| `/web/study?p=<alias>` | `bs_source=study:<alias>` | `human` |
| `/web/botlab?bot=<level>` | `bs_source=botlab:<level>` | `bot` |

These routes only exist when the site runs with `BOTSHIELD_COLLECT=1`. The API reads the cookie, validates its format and stores the label inside the telemetry, in the `_collect.source` field. `hg_features` turns that field into the `label`, `source` and `subject` columns of the CSV.

### 4.2 Data sources

| Source | Content | Use |
|---|---|---|
| Real people | 73 sessions from 13 people, collected through `/web/study` and exported from PostgreSQL | Training and evaluation |
| Known bots | `botlab` levels `L0b`, `L2`, `L3a` and `L4a`, collected locally (50 sessions per level) and on the server | Training and evaluation |
| Held-out bots | `botlab` levels `L3b` and `L4b` | Evaluation only: never used for training |
| Synthetic | 500 human sessions picked at random from `datasets/synthetic.csv` | Training, to make up for the little variety in the human data |

### 4.3 Cleaning

- Sessions without a label are dropped.
- Only sessions with at least 5 keys are used, because below that the API answers `abstain` without asking the model. That is why level `L1`, which fills in the form without pressing keys, is not part of training.
- Human sessions that look automated (for example, bot tests run from `/web/study`) are flagged as suspicious and not used.
- Aliases that belong to the same person are merged, so the per-person validation does not count them twice.

### 4.4 Weights

Since each person made a different number of logins, the model spreads the session weights so that no person dominates training:

- Each real person weighs the same, however many sessions they have.
- The synthetic sessions together weigh the same as all the real people together.
- The bots together weigh the same as all the humans (real and synthetic).

---

## 5. The model

### 5.1 Why a Random Forest

A `scikit-learn` *Random Forest* was chosen for three reasons:

- **Explainable**: each decision can be broken down into the questions the trees asked, which is not possible with black-box models.
- **Tolerates missing data**: many sessions have no mouse (mobile, keyboard only) or not enough keys to compute some features.
- **Fast**: feature extraction and prediction for a session take a few milliseconds, which allows deciding in real time.

### 5.2 Configuration

The model is a two-step `Pipeline`:

1. **`SimpleImputer`**: replaces each `NaN` with the training median and adds a `0/1` column saying the value was missing. That way, having no mouse is also information for the model.
2. **`RandomForestClassifier`**:

| Parameter | Value | Meaning |
|---|---|---|
| `n_estimators` | `200` | Number of trees; the final score is the mean of their votes. |
| `max_depth` | `12` | Maximum depth of each tree. |
| `min_samples_leaf` | `3` | Minimum sessions per leaf, to avoid rules tailored to a single session. |
| `random_state` | `42` | Fixed seed so training is reproducible. |

The deployed model uses **41 behavioural features** grouped into keyboard, mouse, clicks, timing and form, computed by `hg_features` (version `0.2.0`). The column order is stored inside the model so the API builds them exactly the same way.

### 5.3 Model versions

| Version | Data | Script |
|---|---|---|
| Initial | Synthetic data only | `train.py` |
| Deployed (2026-11-24) | Real people + 500 synthetic + bots (`real+sint_ant` configuration) | `cv_compare.py --save real+sint_ant` (`data` branch, not included) |

`train.py` trains on a single CSV and balances the classes with `class_weight="balanced"`; `cv_compare.py` uses the same hyperparameters but applies the weights from [section 4.4](#44-weights).

---

## 6. Evaluation

To check that the model generalises and does not memorise specific people, it is evaluated with **per-person cross-validation** (*leave-one-person-out*): it is trained on 12 of the 13 people and tested on the one left out, and this is repeated for each of them. The bots are spread over the same number of folds, stratified by level. The human percentages are the mean of each person's results.

Four configurations were compared: the previous model without retraining (`actual`), real data only (`real`), real data plus synthetic data tuned to the real humans (`real+sint_cal`) and real data plus the original synthetic data (`real+sint_ant`). The last one is the deployed one.

| Metric | Value |
|---|---|
| Human sessions that pass without a CAPTCHA | 97.1 % |
| Human sessions with a CAPTCHA | 2.9 % |
| Human sessions blocked | 0 % |
| Known bots detected (`verify` or `block`) | 100 % |
| Known bots blocked outright | 98.9 % |
| Held-out bots (`L3b`, `L4b`) detected | 100 % |
| Held-out bots blocked outright | 83.0 % |

These results should be read with caution: 73 sessions from 13 people is a small sample, and the bots come from the same lab that designed the detector.

### Most important features

Mean importance of each feature across the 200 trees (*Mean Decrease in Impurity*):

| Feature | Importance | Meaning |
|---|---|---|
| `t_first_input` | 16.5 % | Time from the start of the attempt to the first input |
| `dd_cv` | 9.7 % | Regularity of the rhythm between keys |
| `pause_before_click` | 9.0 % | Pause between the last mouse movement and the click |
| `click_dur_median` | 8.9 % | Time the mouse button is held down |
| `move_duration` | 8.6 % | Duration of the mouse movements |
| `t_fill` | 6.9 % | Time from the first input to the submit |

The model relies mostly on timing. That is its strength against today's bots, but also its limit: a bot that waits before it starts typing would get closer to the human values on the most important feature.

---

## 7. Explainability

`explain.py` shows why the model gives a session a particular score. For each tree, it starts from the share of bots at the root and, at each question the tree asks (for example, «`dd_cv` ≤ 0.31?»), it credits the change in that share to the feature in the question. Averaging over the 200 trees, **the base plus the sum of contributions matches the score exactly**, with no approximations and no extra libraries.

For one session, the report shows:

- The bot probability and the decision the API would make.
- How many trees vote bot and how many human, and whether the result is clear-cut or doubtful.
- The features that push most towards bot and towards human, with their value and the typical human and bot values.

With a folder, it prints one line per session with the score, the decision and the feature that weighs most in each direction.

---

## 8. Installation and usage

### 8.1 Installation

From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r ml/requirements.txt
```

`hg_features` does not need installing: the scripts add `packages/` to the Python path automatically.

### 8.2 Generate the synthetic dataset

```bash
python ml/make_dataset.py                                        # 1,000 humans + 1,000 bots -> ml/datasets/synthetic.csv
python ml/make_dataset.py --n 500 --seed 7 --save-json ml/datasets/synthetic_json
```

### 8.3 Train

```bash
python ml/train.py                                               # ml/datasets/synthetic.csv -> ml/artifacts/model.joblib
python ml/train.py --csv data/features.csv --out ml/artifacts/model_test.joblib
```

*(Note: without `--out`, `train.py` overwrites the deployed model `ml/artifacts/model.joblib`. If the `hg_features` version changes, the model must be retrained.)*

### 8.4 Predict and explain

```bash
# Bot probability of SDK JSON files or of every session in a folder
python ml/predict.py session.json
python ml/predict.py data/raw

# Explanation of a session, with every feature or only the main ones
python ml/explain.py data/raw/<session>.json
python ml/explain.py data/raw/<session>.json --all
python ml/explain.py data/raw/<session>.json --top 10

# One-line summary for each session in a folder
python ml/explain.py data/raw
```

---

## 9. Glossary

| Term | Meaning |
|---|---|
| **Score** | Bot probability between 0 and 1 returned by the model; the mean of the votes of the 200 trees. |
| **Feature** | Numeric value computed from the telemetry, such as the rhythm between keys or the duration of a click. |
| **Session** | A full login attempt, with the telemetry the SDK sent to the API. |
| **Imputation** | Replacing a missing value (`NaN`) with a reference value, here the training median. |
| **Leave-one-person-out** | Validation in which each person is left out of training once and used to test the model. |
| **Held-out bot** | Bot level (`L3b` or `L4b`) never included in training, to check whether the model detects techniques it has not seen. |
| **Synthetic data** | Sessions generated by `synth.py` that mimic the SDK format; they do not come from real people or real bots. |
| **Model card** | `model_card.json`: human-readable summary of how the model was trained and of its metrics. |
| **Importance** | Relative weight of each feature in the trees' decisions, computed as the mean impurity decrease it brings. |
