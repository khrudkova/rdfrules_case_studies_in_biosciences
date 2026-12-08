# Rule mining over large knowledge graphs: two case studies in biosciences

This repository contains the data, Jupyter notebooks, and configuration pipelines for the paper **"Rule mining over large knowledge graphs: two case studies in biosciences"**. 

The case studies use RDFRules, an extension of AMIE, to mine relational rules in KG-COVID-19 and KG-Microbe. Instantiated rule bodies show the recorded graph relations that support a prediction.

---

## 📂 Repository Structure

The repository is divided into two main directories corresponding to the two case studies presented in the paper.

### 1. `kg-microbe/`
The [KG-Microbe instructions](kg-microbe/README.md) document how to reproduce the 40-output cultivation-medium evaluation from the frozen graphs, fitted models, and predictions. They also describe the [RDFRules inspection and historical examples](kg-microbe/README.md#inspection-and-historical-examples). The earlier 10-class notebooks and original mining templates are in [legacy](kg-microbe/legacy/README.md).

### 2. `kg-covid19/`
This directory contains resources for exploring candidate drug repurposing associations and drug–protein pathways in KG-COVID-19.

* **`data/`**: 
  * `kg-covid-19_nometa_shortened_20200925.nt`: The preprocessed snapshot of the KG-COVID-19 graph with metadata removed and URIs abbreviated.
  * `kg-covid-19_nometa_shortened_20200925.completed_withconst.nt`: The dataset after the rule-based knowledge graph completion phase.
* **`pipelines/`**: Contains the specific RDFRules JSON configurations used to run the exploratory analyses and pathway discoveries.
  * `kg_completion_high_confidence_rules.json`: Pipeline for imputing missing triples during preprocessing.
  * `find_drugs_ace1_ace2_via_intermediary.json`: Identifies drugs interacting with ACE1 and indirectly with ACE2.
  * `explore_indirect_drug_interactions_ace1_ace2.json`: Searches for indirect network connections for dual-target drugs.
  * `identify_shared_mechanistic_drug_targets.json`: Performs a mechanistic deep-dive to find common third-protein interactions (e.g., AGTR1).
  * `analyze_general_entities_co_interacting_ace1_ace2.json`: Analyzes the common characteristics of entities interacting with both ACE1 and ACE2.
  * `identify_gene_intermediaries_ace1_ace2.json`
  * `explore_alternative_interaction_paths.json`
  * `find_pathways_ace1_ace2_no_category_filter.json`

---

## 🚀 Getting Started

### Prerequisites
* **RDFRules**: The rule mining framework is open-source and can be accessed at [GitHub](https://github.com/propi/rdfrules) or the [RDFRules Website](https://rdfrules.vse.cz/index.html).
* **Git LFS**: Required to download the large `.ttl` and `.nt` graph datasets successfully. 
* **Hardware**: The reported KG-Microbe rule-mining runs used a server with 90 GB of RAM. Score reproduction uses the saved outputs.

### Usage
1. Clone the repository and ensure Git LFS pulls the large data files located in the `data/` directories.
2. For **KG-Microbe**, follow the [frozen evaluation instructions](kg-microbe/README.md).
3. For **KG-COVID-19**, use the pre-completed graphs in `kg-covid19/data/` alongside the JSON configurations in `kg-covid19/pipelines/` to replicate the rule discovery processes via RDFRules.

---

## 📖 Citation

Cite the manuscript relevant to your use of the repository.

- **Two-case-study manuscript.** Hrudková, K., Kliegr, T., Ludvíková, D., Šimečková, J., Zeman, V., Yershova, Y., & Joachimiak, M. P. *Rule mining over large knowledge graphs: two case studies in biosciences*.
- **IJCLR 2026.** Hrudková, K., Kliegr, T., Ludvíková, D., Zeman, V., Yershova, Y., & Joachimiak, M. P. (2026). *Preserving Biological Semantics: Relational Rule Learning for Media Prediction under Incomplete Evidence*. IJCLR 2026.
