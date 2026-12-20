// Neo4j Schema Setup for PaperCheck KG
// Ontology: 5 Node Types, 6 Edge Types
// All writes use idempotent MERGE against these uniqueness constraints.

// Node Uniqueness Constraints
CREATE CONSTRAINT paper_id_unique IF NOT EXISTS
FOR (n:Paper) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT author_id_unique IF NOT EXISTS
FOR (n:Author) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT method_id_unique IF NOT EXISTS
FOR (n:Method) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT dataset_id_unique IF NOT EXISTS
FOR (n:Dataset) REQUIRE n.id IS UNIQUE;

CREATE CONSTRAINT metric_id_unique IF NOT EXISTS
FOR (n:Metric) REQUIRE n.id IS UNIQUE;

// Lookup Indexes for Fast Exploration & Filtering
CREATE INDEX paper_title_idx IF NOT EXISTS FOR (n:Paper) ON (n.label);
CREATE INDEX author_name_idx IF NOT EXISTS FOR (n:Author) ON (n.label);
CREATE INDEX method_name_idx IF NOT EXISTS FOR (n:Method) ON (n.label);
CREATE INDEX dataset_name_idx IF NOT EXISTS FOR (n:Dataset) ON (n.label);
CREATE INDEX metric_name_idx IF NOT EXISTS FOR (n:Metric) ON (n.label);

CREATE INDEX paper_arxiv_idx IF NOT EXISTS FOR (n:Paper) ON (n.arxiv_id);
CREATE INDEX entity_canonical_idx IF NOT EXISTS FOR (n:Method) ON (n.canonical_key);
