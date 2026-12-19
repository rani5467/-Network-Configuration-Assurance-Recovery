# NCA-R
## Network Configuration Assurance & Recovery

NCA-R is a BTS ASRI academic project focused on network configuration
management, validation, security assurance, and assisted recovery.

The current implementation is an experimental lab prototype using
Cisco IOS devices, Oxidized, Git, GNS3, and Python.

## Project objectives

- Maintain versioned backups of network device configurations.
- Compare saved configurations against a defined network intent.
- Detect selected configuration errors.
- Generate JSON validation evidence.
- Discover network devices and links through the GNS3 API.
- Present project information through a web dashboard.
- Develop a foundation for assisted configuration recovery.

## Implemented capabilities

### Configuration history
- Retrieves device configurations from the Oxidized Git repository.
- Identifies repository revisions and configuration versions.
- Associates validation results with configuration evidence.

### Configuration validation

The current validation engine implements:

| Rule | Description |
|---|---|
| NET-004 | Checks explicit switchport trunk mode |
| NET-005 | Checks allowed VLANs against network intent |
| NET-006 | Checks native VLAN configuration |

Validation reports include result details and SHA-256 evidence hashes.

### GNS3 topology discovery
- Connects to the GNS3 API.
- Retrieves project and topology information.
- Discovers nodes, interfaces, and links.
- Distinguishes GNS3 link state from actual interface operational state.

### Web platform

A FastAPI application provides API endpoints and an initial web dashboard.

## Technology stack

- Python 3.11
- FastAPI and Uvicorn
- Jinja2
- Oxidized and Git
- GNS3 API
- Cisco IOS / IOSv lab devices

## Installation

Clone the repository into a new directory:

    git clone https://github.com/rani5467/-Network-Configuration-Assurance-Recovery.git nca-r
    cd nca-r

Create a virtual environment and install dependencies:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Start the development server:

    uvicorn nca_platform.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000 in your browser.
