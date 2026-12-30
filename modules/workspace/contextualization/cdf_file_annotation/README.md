# Workspace File Annotation

This is a template for setting up file annotation in your workspace.

## Setup Instructions

1. Copy the functions, workflows, and other resources from `quickstart/contextualization/cdf_file_annotation/` to this folder
2. Update the `default.config.yaml` with your organization-specific values
3. Configure the variables in `config.dev.yaml` under `workspace.contextualization.cdf_file_annotation`
4. Uncomment the module in `config.dev.yaml` selected modules

## Configuration Variables

The following variables need to be configured:

- `annotationDatasetExternalId`: Dataset for file annotation resources
- `workflowExternalId`: Workflow external ID for the annotation pipeline
- `groupSourceId`: Azure AD group source ID for authentication

Refer to the quickstart file annotation module for a complete working example.
