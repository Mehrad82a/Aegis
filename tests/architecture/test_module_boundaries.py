import ast
from pathlib import Path
from typing import Dict, List, Set
import pytest


SRC_ROOT = Path(__file__).resolve().parents[2] / 'src'
MODULES_ROOT = SRC_ROOT / 'modules'
SHARED_KERNEL_ROOT = SRC_ROOT / 'shared_kernel'


ALLOWED_MODULE_DEPENDENCIES: Dict[str, Set[str]] = {
    'identity': set(),
    'ledger': set(),
    'fraud_engine': set(),
    'search_analytics': set(),
    'transfers': {'ledger', 'fraud_engine'},
}


def _extract_imports(file_path: Path) -> List[str]:
    source = file_path.read_text(encoding='utf-8')
    tree = ast.parse(source, filename=str(file_path))
    imports: List[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)

    return imports



@pytest.mark.architecture
def test_shared_kernel_never_imports_domain_modules() -> None:
    violations: List[str] = []

    for py_file in SHARED_KERNEL_ROOT.rglob('*.py'):
        for imported in _extract_imports(py_file):
            if imported == 'modules' or imported.startswith('modules.'):
                violations.append(
                    f'{py_file.relative_to(SRC_ROOT)} illegally imports {imported}'
                )

    assert not violations, '\n'.join(violations)




@pytest.mark.architecture
def test_modules_respect_allowed_dependency_dag() -> None:
    violations: List[str] = []

    for module_name, allowed_targets in ALLOWED_MODULE_DEPENDENCIES.items():
        module_dir = MODULES_ROOT / module_name
        assert module_dir.exists(), f'Expected module directory missing: {module_dir}'

        for py_file in module_dir.rglob('*.py'):
            for imported in _extract_imports(py_file):
                if not imported.startswith('modules.'):
                    continue
                parts = imported.split('.')
                target_module = parts[1] if len(parts) > 1 else ''
                if target_module == module_name:
                    continue

                if target_module not in allowed_targets:
                    violations.append(
                        f'Module "{module_name}" ({py_file.relative_to(SRC_ROOT)}) '
                        f'cannot import "{imported}". Allowed cross-module deps: {allowed_targets}'
                    )

    assert not violations, '\n'.join(violations)



@pytest.mark.architecture
def test_modules_never_import_external_models_views_or_serializers() -> None:
    forbidden_submodules = {'models', 'views', 'serializers'}
    violations: List[str] = []

    for module_dir in MODULES_ROOT.iterdir():
        if not module_dir.is_dir() or module_dir.name.startswith('__'):
            continue

        current_module = module_dir.name
        for py_file in module_dir.rglob('*.py'):
            for imported in _extract_imports(py_file):
                if not imported.startswith('modules.'):
                    continue
                parts = imported.split('.')
                if len(parts) >= 3 and parts[1] != current_module:
                    if parts[2] in forbidden_submodules:
                        violations.append(
                            f'Boundary leak in {py_file.relative_to(SRC_ROOT)}: '
                            f'cannot directly import "{imported}". '
                            f'Use service/selector contracts instead.'
                        )

    assert not violations, '\n'.join(violations)


