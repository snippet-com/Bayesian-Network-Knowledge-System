from neo4j import GraphDatabase

URI = "neo4j://127.0.0.1:7687"
USERNAME = "neo4j"
PASSWORD = "awan2785"

driver = GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD))

def test_connect():
    try:
        with driver.session() as session:
            result = session.run("RETURN 'connected to Neo4j' AS msg")
            print(result.single()["msg"])
    except Exception as e:
        print("Connection failed:", e)

if __name__ == "__main__":
    test_connect()