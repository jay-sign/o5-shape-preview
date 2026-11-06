import re

path = r"c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\server.py"
with open(path, "rb") as f:
    content = f.read()

# Replace self._list_projects(req_id, {}) in _set_data_dir, _delete_project, _rename_project
# Let's inspect occurrences
occurrences = list(re.finditer(b"self\\._list_projects\\(req_id, \\{\\}\\)", content))
print(f"Found {len(occurrences)} occurrences of self._list_projects(req_id, {{}})")

# We replace occurrences at line 694, 1089, 1104
# Note that in _list_projects itself, it's defined as def _list_projects(self, req_id, _params):
content = content.replace(b"self._list_projects(req_id, {})", b"self._list_projects(0, {})")

with open(path, "wb") as f:
    f.write(content)

print("Updated server.py successfully.")
