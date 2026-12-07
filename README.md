# TIRIAS

**An AI-powered computer assistant focused on safer, more natural interaction with your computer.**

TIRIAS is an independent software project by **Raymond Maina**. The goal is to make everyday computer use more helpful through conversational interaction, approved computer actions, and an extensible skill system.

> **Project status: In active development**
>
> TIRIAS is a prototype, not a finished commercial product. Features, setup steps, supported platforms, and reliability are still being developed and tested. The current project should not be described as fully offline: local/offline operation is a development goal, while some current AI functionality may rely on an online provider.

---

## The vision

TIRIAS aims to become a personal computer assistant that can:

- Understand requests through a conversational interface.
- Help users carry out routine computer tasks.
- Work with registered applications and explicitly approved actions.
- Use an extensible system of skills and tools.
- Ask for confirmation before sensitive or consequential actions.
- Give users clearer control over what the assistant is allowed to do.

The long-term direction is a portable, adaptable assistant that can be configured for different computers instead of assuming every device has the same hardware, applications, or operating system.

## Design principles

### Safety before autonomy
TIRIAS is being designed around controlled actions rather than unrestricted computer access. The intended approach includes registered applications and actions, permission checks, confirmation for sensitive operations, and an auditable record of actions.

### User control
The user should be able to understand what TIRIAS is doing, approve important actions, and decide which capabilities are available.

### Adaptability
Different computers have different hardware, operating systems, applications, and capabilities. TIRIAS should detect and work within the environment it is actually running in.

### Privacy and local capability
A key development goal is to increase local processing and make more functionality available without an internet connection. This is a roadmap objective, not a claim that every current feature works offline.

## Current development

The repository is being developed as a modular Python application. Work has included:

- A conversational engine and AI-provider integration.
- Foundations for application registration and controlled application actions.
- A skill-system foundation for extending assistant capabilities.
- Safety-oriented execution design, including permission and confirmation boundaries.
- Automated tests for core behaviour.

The exact feature set is evolving. Not every planned capability is complete, and compatibility may vary by machine.

## Roadmap

The development roadmap includes:

1. **Stabilise the core** — improve architecture, error handling, and automated test coverage.
2. **Make actions dependable** — strengthen the application registry, action allowlists, permission checks, and confirmation flows.
3. **Improve hardware and OS awareness** — detect available capabilities instead of assuming a fixed device configuration.
4. **Expand the skill system** — make integrations modular, documented, and testable.
5. **Improve privacy and offline support** — move suitable capabilities to local models and local services where practical.
6. **Build a demonstrable product** — create a clear installation process, user documentation, security review, and repeatable demonstrations.
7. **Explore partnerships** — evaluate opportunities for device testing, technical mentorship, integrations, and responsible commercial development.

## Technology

TIRIAS is primarily developed in Python. The project is evolving, and its dependencies and supported environments may change as development progresses.

## Getting started

This repository is under active development, so installation and setup instructions may change between versions.

1. Clone the repository:
   ```bash
   git clone https://github.com/Raymm-CEH/TIRIAS.git
   cd TIRIAS
   ```
2. Review the project files and setup scripts before running them.
3. Use a Python environment dedicated to the project.
4. Install only the dependencies documented by the current project configuration.
5. Run the project using the entry point and instructions documented for the version you are testing.

**Important:** Do not run experimental automation on a computer containing important data without first reviewing the actions it can perform. Test new functionality in a safe environment and keep backups.

## Contributing and feedback

TIRIAS is an independent project and feedback is welcome. Useful feedback includes:

- Reproducible bug reports.
- Suggestions for safer computer interaction.
- Compatibility reports for different hardware and operating systems.
- Ideas for useful, well-scoped skills and integrations.
- Feedback on installation, documentation, and user experience.

Please include your operating system, Python version, steps to reproduce a problem, and relevant error messages when reporting a bug. Do not publish passwords, API keys, private files, or other sensitive information in an issue.

## Partnership and collaboration

I am interested in learning from developers, researchers, hardware manufacturers, and organisations exploring more useful and controllable AI-assisted computing.

Potential areas for future collaboration include prototype evaluation, device compatibility testing, technical mentorship, integrations, and product development. TIRIAS is not currently an official Lenovo product or endorsed by Lenovo.

## About the founder

**Raymond Maina**  
Founder and developer of TIRIAS  
Kenya

TIRIAS is a learning-driven, independently developed project. AI-assisted development tools have been used during parts of its development. The aim is to keep improving the engineering, testing, security, and documentation behind the project.

## Disclaimer

TIRIAS is experimental software provided for evaluation and development. It may contain bugs, incomplete features, or security limitations. Use it at your own risk, review its code before granting permissions, and do not rely on it for safety-critical or high-impact tasks.

---

**TIRIAS — making computer interaction more intelligent, controlled, and adaptable.**
