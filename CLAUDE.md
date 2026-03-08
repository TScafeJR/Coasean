# Coasean

This repo is for me to test an agent arena to test out economic incentives.

## Stack
- Python, FastAPI
- Linting: Black

## Rules
- Prefer existing patterns over introducing new ones
- Keep changes minimal and focused — do not refactor beyond what is asked
- Run tests before marking work as done

## Context Routing
- Scoped context files exist in subdirectories — read the nearest one before making changes
- Each subdirectory file inherits from this root and adds scope-specific rules

## Agent Memory System

### Before Working
- Read this file for global context
- Follow Context Routing to the relevant subdirectory file
- Check .memory/decisions.md before architectural changes
- Check .memory/patterns.md before implementing common functionality

### After Work
- Update relevant memory files if conventions changed
- Log decisions to .memory/decisions.md (ADR format)
- Log patterns to .memory/patterns.md
- Uncertain inferences → .memory/inbox.md (never canonical files)

### Safety
- Never record secrets, API keys, or user data
- Never overwrite decisions — mark as [superseded]
- Never promote from inbox without user confirmation
