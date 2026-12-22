CREATE TABLE IF NOT EXISTS team_members (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(120) NOT NULL,
    role VARCHAR(40) NOT NULL DEFAULT 'Security Analyst',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS assets (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    type VARCHAR(30) NOT NULL DEFAULT 'Server',
    criticality VARCHAR(10) NOT NULL DEFAULT 'Medium',
    owner VARCHAR(100) DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS incidents (
    id SERIAL PRIMARY KEY,
    title VARCHAR(150) NOT NULL,
    description TEXT DEFAULT '',
    severity VARCHAR(10) NOT NULL DEFAULT 'Medium',
    status VARCHAR(15) NOT NULL DEFAULT 'Open',
    asset VARCHAR(100) DEFAULT '',
    assignee_id INTEGER REFERENCES team_members(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS activity_log (
    id SERIAL PRIMARY KEY,
    action VARCHAR(30) NOT NULL,
    entity VARCHAR(30) NOT NULL,
    detail VARCHAR(250) DEFAULT '',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

INSERT INTO team_members (name, email, role) VALUES
('Ayesha Khan', 'ayesha@vulntrack.local', 'Security Analyst'),
('Bilal Ahmed', 'bilal@vulntrack.local', 'DevOps Engineer'),
('Sara Malik', 'sara@vulntrack.local', 'Developer'),
('Hamza Raza', 'hamza@vulntrack.local', 'Manager');

INSERT INTO assets (name, type, criticality, owner) VALUES
('web-portal', 'Web App', 'Critical', 'Sara Malik'),
('edge-gw-01', 'Network', 'High', 'Bilal Ahmed'),
('mail-server', 'Server', 'High', 'Bilal Ahmed'),
('vpn', 'Network', 'Medium', 'Ayesha Khan'),
('aws-s3-backups', 'Cloud', 'High', 'Bilal Ahmed'),
('marketing-site', 'Web App', 'Low', 'Sara Malik'),
('customer-db', 'Database', 'Critical', 'Ayesha Khan');

INSERT INTO incidents (title, description, severity, status, asset, assignee_id) VALUES
('SQL injection in login form', 'Unsanitised input reaches the users query', 'Critical', 'Open', 'web-portal', 3),
('Outdated OpenSSL on gateway', 'CVE patch pending for edge gateway', 'High', 'In Progress', 'edge-gw-01', 2),
('Phishing email reported', 'Fake payroll mail sent to finance team', 'Medium', 'In Progress', 'mail-server', 1),
('Weak password policy', 'No complexity rules on VPN accounts', 'Medium', 'Open', 'vpn', 1),
('Open S3 bucket', 'Public read removed and verified', 'High', 'Resolved', 'aws-s3-backups', 2),
('Missing HTTP security headers', 'Add CSP and HSTS headers', 'Low', 'Open', 'marketing-site', 3),
('Unencrypted backups of customer DB', 'Enable encryption at rest', 'Critical', 'Open', 'customer-db', 1);

INSERT INTO activity_log (action, entity, detail) VALUES
('seed', 'system', 'VulnTrack database initialised with demo data');
