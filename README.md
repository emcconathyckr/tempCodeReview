# CKE Integration CookieCutterTemplates

Cookiecutter templates for creating AWS Integration Pipeline projects with modern Python tooling and best practices.

## Table of Contents

- [Overview](#overview)
- [Available Templates](#available-templates)
- [Installation](#installation)
- [Usage](#usage)
  - [Quick Start](#quick-start)
  - [Using Makefile](#using-makefile)
  - [Project Configuration](#project-configuration)
- [Template Structure](#template-structure)
- [Examples](#examples)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)

## Overview

[Cookiecutter](https://cookiecutter.readthedocs.io/en/stable/README.html) is a tool for creating projects from cookiecutters (project templates).

This repository provides standardized project templates for CKE AWS Integration Pipelines, ensuring consistency across projects with pre-configured tooling, testing frameworks, and deployment pipelines.

## Available Templates

### Base (Default) <!>
A base Python application with baseline python tooling. Recommended for most projects.

**Features:**
- Python 3.12
- Virtual environment setup
- Basic testing framework
- Pre-commit hooks
- AWS Lambda support
- Makefile for common tasks

### Future
A base Python application with modern python testing, tooling, and heavily enforced standards.

**Features:**
- All Base features
- Advanced linting and formatting
- Comprehensive test coverage requirements
- Stricter code quality standards
- Enhanced CI/CD integration

### Serverless Apps (Deprecated)
> [!WARNING]
> This template is deprecated but exists for backwards compatibility. Use Base or Future templates for new projects.

- [Deprecated Pipeline Documentation](https://ckecorp.atlassian.net/wiki/spaces/IICS/pages/1918599172/AWS+Integrations+Pipeline+Architecture+Overview)

## Installation

> [!NOTE]
> Ensure you have Python 3.8+ installed before proceeding.

### Install pipx (Ubuntu/Debian)

```bash
# Install pipx (skip if already installed)
python3 -m pip install pipx
python3 -m pipx ensurepath

# Install pipenv using pipx
pipx install pipenv
```

### Install Cookiecutter

Using pipx (recommended):

```bash
pipx install cookiecutter
```

Alternatively, using pip:

```bash
pip install --user cookiecutter
```

## Usage

> [!IMPORTANT]
> Ensure you have proper GitHub SSH access to CKE repos before proceeding.

### Quick Start

Navigate to where you want to create your new project:

```bash
cd /path/to/your/projects
```

Run cookiecutter pointing to this repository:

```bash
# Use the main branch (recommended)
cookiecutter gh:CKERestaurants/CookieCutterTemplates --checkout main

# Or use a specific branch for testing
# cookiecutter gh:CKERestaurants/CookieCutterTemplates --checkout <branch-name>
```

If the GitHub method doesn't work, clone the repository first:

```bash
# Clone the repository
git clone git@github.com:CKERestaurants/CookieCutterTemplates.git

# Use local path
cookiecutter ~/code/team/integrations/repos/CookieCutterTemplates
```

### Using Makefile

Simplify project creation with the provided Makefile:

```bash
# See all available templates
make help

# Create a Base application (recommended)
make base

# Create a Future application (modern standards)
make future
```

### Project Configuration

You'll be prompted to enter the following information:

| Field | Description | Example |
|-------|-------------|----------|
| `project_name` | Project name (max 20 chars) | `my-integration` |
| `project_description` | Short description | `Integration for XYZ data source` |
| `project_repo` | GitHub repository name | `my-integration-pipeline` |
| `project_author` | Your email address | `developer@cke.com` |

#### Hidden Variables

These variables are automatically generated:

- `__project_slug` - Cleaned project name (max 20 chars)
- `__project_seed` - Random seed for test data generation
- `__project_python_version` - Python version (default: 3.12)

## Template Structure

```
CookieCutterTemplates/
├── application-dev/
│   ├── base/                      # Base template (recommended)
│   │   └── {{ cookiecutter.__project_slug }}/
│   │       ├── src/
│   │       │   ├── lambda_handler.py
│   │       │   ├── config.py
│   │       │   └── tests/
│   │       ├── requirements.in
│   │       ├── Makefile
│   │       └── README.md
│   └── future/                    # Future template (modern standards)
│       └── {{ cookiecutter.__project_slug }}/
├── serverless-apps/               # Deprecated template
├── cookiecutter.json              # Template configuration
├── Makefile                       # Template creation shortcuts
└── README.md                      # This file
```

## Examples

### Creating a new App Integration Project

```bash
# Navigate to your workspace
cd ~/code/team/integrations/repos/

# Create new project using Base template
cookiecutter gh:CKERestaurants/CookieCutterTemplates --checkout main

# Follow the prompts:
# project_name: Client Integration
# project_description: Daily client data extraction
# project_repo: AWS-ClientPipeline
# project_author: developer@cke.com

# Navigate to the new project
cd client-integration

# Setup the project
python -m venv .venv
source .venv/bin/activate
make setup/python
```

### Using a Specific Template Branch

```bash
# Test a feature branch before it's merged
cookiecutter gh:CKERestaurants/CookieCutterTemplates --checkout feature/new-template
```

### Batch Project Creation

```bash
# Create multiple projects with the Makefile
# For the most part this is used for testing this repo
for project in api-integration db-sync file-processor; do
  make base
  # Enter project details when prompted
done
```

## Troubleshooting

### Cookiecutter Installation Issues

**Problem:** `cookiecutter: command not found`

```bash
# Ensure pipx bin directory is in PATH
python3 -m pipx ensurepath

# Restart your shell or source your profile
source ~/.bashrc  # or ~/.zshrc

# Verify installation
cookiecutter --version
```

### GitHub Access Issues

**Problem:** Permission denied when accessing GitHub repository

```bash
# Verify SSH key is added to GitHub
ssh -T git@github.com

# If not configured, add your SSH key
cat ~/.ssh/id_rsa.pub
# Copy and add to GitHub: Settings → SSH and GPG keys
```

**Problem:** `Repository not found` error

```bash
# Use HTTPS instead of SSH
cookiecutter https://github.com/CKERestaurants/CookieCutterTemplates.git

# Or clone locally first
git clone https://github.com/CKERestaurants/CookieCutterTemplates.git
cookiecutter ./CookieCutterTemplates
```

### Template Generation Issues

**Problem:** Project name validation errors

> [!TIP]
> Keep project names under 20 characters and use lowercase with hyphens (e.g., `my-project`)

**Problem:** Template fails to generate

```bash
# Clear cookiecutter cache
rm -rf ~/.cookiecutter_replay/

# Try again with verbose output
cookiecutter gh:CKERestaurants/CookieCutterTemplates --checkout main --verbose
```

### Python Version Issues

**Problem:** Wrong Python version in generated project

```bash
# Check available Python versions
ls /usr/bin/python*

# Install Python 3.12 if needed (Ubuntu)
sudo apt update
sudo apt install python3.12 python3.12-venv

# Recreate venv with correct version
cd your-project
rm -rf .venv
python3.12 -m venv .venv
```

### Makefile Issues

**Problem:** `make: command not found`

```bash
# Install make (Ubuntu/Debian)
sudo apt install build-essential

# Verify installation
make --version
```

**Problem:** Makefile targets not working

```bash
# Ensure you're in the correct directory
pwd  # Should be in CookieCutterTemplates root

# List available targets
make help
```

### Getting Help

If you continue to experience issues:

1. Check the [Cookiecutter documentation](https://cookiecutter.readthedocs.io/)
2. Review the [AWS Integrations Wiki](https://ckecorp.atlassian.net/wiki/spaces/IICS/)
3. Contact the integrations team via Teams
4. Open an issue in the repository

## Contributing

Contributions to improve the templates are welcome! (We need to keep this updated)

### Making Changes

1. Create a feature branch from `main`
2. Make your changes to the template
3. Test the template generation:
   ```bash
   cookiecutter . --checkout your-branch-name
   ```
4. Submit a pull request with a clear description

### Template Guidelines

- Maintain backwards compatibility when possible
- Update documentation for any new features
- Test templates on both local and GitHub paths
- Follow existing naming conventions
- Keep templates minimal and focused

### Reporting Issues

When reporting issues, please include:

- Cookiecutter version (`cookiecutter --version`)
- Python version (`python --version`)
- Operating system (WSL Version included)
- Full error message
- Any steps to reproduce