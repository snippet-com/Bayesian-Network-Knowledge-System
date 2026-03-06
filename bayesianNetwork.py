
import itertools
import pandas as pd
import sys

# Optional: Neo4j driver import. If Neo4j isn't available the script will fall back to sample data.
try:
    from neo4j import GraphDatabase
    NEO4J_AVAILABLE = True
except Exception:
    GraphDatabase = None
    NEO4J_AVAILABLE = False

from pgmpy.models import DiscreteBayesianNetwork
from pgmpy.factors.discrete import TabularCPD
from pgmpy.inference import VariableElimination

# --- Neo4j Configuration (change if needed) ---
URI = "neo4j://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "awan2785"
DATABASE = "neo4j"

# --- Sample fallback data (used when Neo4j is not reachable) ---
SAMPLE_DATA = [
    {"Disease": "Flu", "Symptom": "Fever"},
    {"Disease": "Flu", "Symptom": "Cough"},
    {"Disease": "Flu", "Symptom": "Headache"},
    {"Disease": "CommonCold", "Symptom": "Runny Nose"},
    {"Disease": "CommonCold", "Symptom": "Sneezing"},
    {"Disease": "Allergy", "Symptom": "Sneezing"},
    {"Disease": "Allergy", "Symptom": "Runny Nose"},
    {"Disease": "Migraine", "Symptom": "Headache"},
]


def fetch_disease_symptom_data():
    """
    Attempt to fetch disease-symptom pairs from Neo4j.
    Returns a list of dicts [{'Disease': d, 'Symptom': s}, ...]
    If Neo4j not available or fails, return empty list (caller may fallback).
    """
    if not NEO4J_AVAILABLE:
        print("Neo4j driver not installed; will use sample data fallback.")
        return []

    driver = None
    records = []
    try:
        driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD), database=DATABASE)
        driver.verify_connectivity()
        print("Successfully connected to Neo4j.")

        query = """
        MATCH (d:Disease)-[:HAS_SYMPTOM]->(s:Symptom)
        RETURN d.name AS Disease, s.name AS Symptom
        """
        with driver.session() as session:
            result = session.run(query)
            for rec in result:
                # rec.data() -> {"Disease": ..., "Symptom": ...}
                records.append(rec.data())
        print(f"Fetched {len(records)} disease-symptom relationships from Neo4j.")
    except Exception as e:
        print(f"Error fetching data from Neo4j: {e}")
    finally:
        if driver:
            try:
                driver.close()
                print("Neo4j connection closed.")
            except Exception:
                pass
    return records


def build_model_from_records(records):
    """
    Build DiscreteBayesianNetwork from a list of {'Disease':d,'Symptom':s} dicts.
    Returns (model, all_diseases, all_symptoms)
    """
    df = pd.DataFrame(records)
    if df.empty or 'Disease' not in df.columns or 'Symptom' not in df.columns:
        raise ValueError("Data must contain 'Disease' and 'Symptom' columns")

    all_diseases = df['Disease'].unique().tolist()
    all_symptoms = df['Symptom'].unique().tolist()

    # Build edge list disease -> symptom
    model_edges = []
    for _, row in df.iterrows():
        model_edges.append((str(row['Disease']), str(row['Symptom'])))

    model = DiscreteBayesianNetwork(model_edges)

    # ------- CPDs --------
    # Use frequency-based priors from data (recommended over uniform)
    disease_counts = df['Disease'].value_counts().to_dict()
    total_counts = sum(disease_counts.values()) if disease_counts else 0
    if total_counts == 0:
        # fallback to uniform if no counts
        num_diseases = len(all_diseases)
        if num_diseases == 0:
            raise ValueError("No diseases found in data")
        for disease in all_diseases:
            prior = 1.0 / num_diseases
            values = [[1 - prior], [prior]]  # rows: P(0), P(1)
            cpd = TabularCPD(variable=disease, variable_card=2, values=values)
            model.add_cpds(cpd)
    else:
        for disease in all_diseases:
            prior = disease_counts.get(disease, 0) / total_counts
            # enforce a tiny floor to avoid zeros if you want (optional)
            values = [[1 - prior], [prior]]  # rows: P(0), P(1)
            cpd = TabularCPD(variable=disease, variable_card=2, values=values)
            model.add_cpds(cpd)

    # Symptom CPDs (noisy-OR style)
    prob_if_disease_present = 0.9
    prob_if_disease_absent = 0.05  # background chance

    # map symptom -> list of parent diseases
    symptom_parents = {}
    for parent, child in model_edges:
        symptom_parents.setdefault(child, []).append(parent)

    for symptom in all_symptoms:
        parents = symptom_parents.get(symptom, [])
        if not parents:
            # symptom has no parent disease in data - small background prob
            values = [[1 - prob_if_disease_absent], [prob_if_disease_absent]]  # rows: P(0), P(1)
            cpd = TabularCPD(variable=symptom, variable_card=2, values=values)
            model.add_cpds(cpd)
            continue

        if len(parents) == 1:
            p_parent = parents[0]
            # Columns correspond to parent states: parent=0 then parent=1
            # Rows correspond to symptom states: S=0 then S=1
            values = [
                [1 - prob_if_disease_absent, 1 - prob_if_disease_present],  # P(S=0 | parent=0), P(S=0 | parent=1)
                [prob_if_disease_absent, prob_if_disease_present]           # P(S=1 | parent=0), P(S=1 | parent=1)
            ]
            cpd = TabularCPD(variable=symptom, variable_card=2, values=values,
                             evidence=[p_parent], evidence_card=[2])
            model.add_cpds(cpd)
        else:
            parents_list = list(parents)
            combos = list(itertools.product([0, 1], repeat=len(parents_list)))
            p0_list = []
            p1_list = []
            for combo in combos:
                # combo is a tuple of parent states (0/1) in the order of parents_list
                if any(state == 1 for state in combo):
                    pt = prob_if_disease_present
                else:
                    pt = prob_if_disease_absent
                p1_list.append(pt)       # P(S=1 | this parent combination)
                p0_list.append(1 - pt)   # P(S=0 | this parent combination)
            values = [p0_list, p1_list]  # rows: P(0), P(1)
            cpd = TabularCPD(variable=symptom, variable_card=2, values=values,
                             evidence=parents_list, evidence_card=[2] * len(parents_list))
            model.add_cpds(cpd)

    # Validate model
    try:
        valid = model.check_model()
    except Exception:
        valid = False

    if not valid:
        try:
            cpd_vars = {cpd.variable for cpd in model.get_cpds()}
            missing = set(model.nodes()) - cpd_vars
        except Exception:
            missing = "Could not determine missing CPDs"
        raise RuntimeError(f"Model invalid; missing CPDs: {missing}")

    return model, all_diseases, all_symptoms


def predict_from_model(model, all_diseases, all_symptoms, observed_symptoms):
    """
    Run inference on the model given observed_symptoms (list of canonical symptom names).
    Returns dict {disease: probability_float}
    """
    inference = VariableElimination(model)
    # Only include observed symptoms that exist in the model
    evidence = {s: 1 for s in observed_symptoms if s in all_symptoms}
    results = {}
    for disease in all_diseases:
        try:
            q = inference.query(variables=[disease], evidence=evidence, show_progress=False)
            state_names = q.state_names.get(disease, None)
            if state_names:
                # prefer integer 1 if present
                try:
                    idx = state_names.index(1)
                except ValueError:
                    # fallback: assume index 1 is True
                    idx = 1
            else:
                idx = 1
            prob_true = float(q.values[idx])
            results[disease] = prob_true
        except Exception as e:
            print(f"Warning: query for disease '{disease}' failed: {e}")
            results[disease] = 0.0
    return results


def interactive_main():
    # Fetch data (or fallback to sample)
    records = fetch_disease_symptom_data()
    if not records:
        print("Using sample built-in data (Neo4j data not available).")
        records = SAMPLE_DATA.copy()

    try:
        model, all_diseases, all_symptoms = build_model_from_records(records)
    except Exception as e:
        print("Failed to build model:", e)
        sys.exit(1)

    # Build a case-insensitive canonical mapping for symptoms
    canon_map = {s.lower(): s for s in all_symptoms}

    # Show available symptoms to the user for convenience
    # print("\nAvailable symptoms in model:")
    # print(", ".join(sorted(all_symptoms)))
    print("\nEnter observed symptoms separated by commas (e.g. Fever, Cough).")
    print("Or type 'exit' to quit.")

    try:
        user_input = input("\nObserved symptoms: ").strip()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        return

    if user_input.lower() in ('exit', 'quit'):
        print("Goodbye.")
        return

    # Parse input (case-insensitive) and map to canonical names
    if user_input == "":
        observed = []
    else:
        raw = [s.strip() for s in user_input.split(",") if s.strip()]
        observed = []
        unknown = []
        for token in raw:
            key = token.lower()
            if key in canon_map:
                observed.append(canon_map[key])
            else:
                unknown.append(token)

        if unknown:
            print(f"\nWarning: these symptoms are not in the model and will be ignored: {', '.join(unknown)}")

    # Show the evidence being used
    evidence_used = {s: 1 for s in observed if s in all_symptoms}
    print("Evidence passed to model:", evidence_used if evidence_used else "No evidence (empty)")

    # Run inference
    results = predict_from_model(model, all_diseases, all_symptoms, observed)

    # Sort and print percentages
    sorted_results = sorted(results.items(), key=lambda x: x[1], reverse=True)
    print("\n--- Disease Prediction Results (percentages) ---")
    for disease, prob in sorted_results:
        print(f"{disease}: {prob * 100:.2f}%")

    print("\nDone.")


if __name__ == "__main__":
    interactive_main()