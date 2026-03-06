from neo4j import GraphDatabase

# Neo4j credentials
URI = "neo4j://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "awan2785"

# Connect to Neo4j
driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))

# ---------------------------------------------------
# Simple function to read diseases and symptoms
# ---------------------------------------------------
def read_knowledge_file(path="knowledge.txt"):
    entries = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            # Expect lines like:
            # Flu has symptoms Fever, Cough, Headache.
            if "has symptoms" in line:
                disease_part, symptoms_part = line.split("has symptoms")
                disease = disease_part.strip()

                # Remove final period and split symptoms by comma
                symptoms_part = symptoms_part.replace(".", "")
                symptoms = [sym.strip() for sym in symptoms_part.split(",")]

                entries.append((disease, symptoms))

    return entries

# ---------------------------------------------------
# Create nodes and relationships in Neo4j
# ---------------------------------------------------
def create_disease_and_symptom(tx, disease, symptom):
    tx.run("""
        MERGE (d:Disease {name: $disease})
        MERGE (s:Symptom {name: $symptom})
        MERGE (d)-[:HAS_SYMPTOM]->(s)
    """, disease=disease, symptom=symptom)

# ---------------------------------------------------
# Main populate function
# ---------------------------------------------------
def populate(path="knowledge.txt"):
    entries = read_knowledge_file(path)
    count = 0

    with driver.session() as session:
        for disease, symptoms in entries:
            for symptom in symptoms:
                session.execute_write(create_disease_and_symptom, disease, symptom)
                count += 1

    print(f"Done. Added {count} disease–symptom links to Neo4j.")

# ---------------------------------------------------
# Script entry point
# ---------------------------------------------------
if __name__ == "__main__":
    populate()