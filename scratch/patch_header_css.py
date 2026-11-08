import os

# 1. Update experiment-page.css
css_path = r'c:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\src\renderer\src\components\o5\experiment-page.css'
with open(css_path, 'r', encoding='utf-8') as f:
    css = f.read()

# Replace .path and .path span rules to enforce no wrapping and robust truncation
# Check lines around .path
target_rule_1 = '''.o5-v3-root .path span,
.o5-v3-root .path #pw,
.o5-v3-root .path button#pw {
  color: var(--mut);
  font: inherit;
  font-size: 14px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 46%;
  flex: 0 1 auto;
  line-height: inherit;
  text-align: left;
  border: 0;
  background: none;
  padding: 0;
  margin: 0;
}'''

replacement_rule_1 = '''.o5-v3-root .path span,
.o5-v3-root .path #pw,
.o5-v3-root .path button#pw,
#pw {
  color: var(--mut);
  font: inherit;
  font-size: 14px;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  max-width: 46% !important;
  flex: 0 1 auto !important;
  display: inline-block !important;
  min-width: 0 !important;
  line-height: inherit;
  text-align: left;
  border: 0;
  background: none;
  padding: 0;
  margin: 0;
}'''

if target_rule_1 in css:
    css = css.replace(target_rule_1, replacement_rule_1)
    print("Replaced rule 1 in css")
else:
    print("Rule 1 not found verbatim, checking variants")

# Check rule around line 628
target_rule_2 = '.path{flex:1;overflow:hidden}.path span,.path #pw{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:46%;flex:0 1 auto}.path h1{flex:0 1 auto;min-width:0}.path i{flex:none}'
replacement_rule_2 = '.path{flex:1;overflow:hidden;flex-wrap:nowrap!important}.path span,.path #pw,#pw{overflow:hidden!important;text-overflow:ellipsis!important;white-space:nowrap!important;max-width:46%!important;flex:0 1 auto!important;min-width:0!important;display:inline-block!important}.path h1,#ph{flex:0 1 auto!important;min-width:0!important;white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important}.path i{flex:none!important;white-space:nowrap!important}'

if target_rule_2 in css:
    css = css.replace(target_rule_2, replacement_rule_2)
    print("Replaced rule 2 in css")
else:
    print("Rule 2 not found verbatim")

with open(css_path, 'w', encoding='utf-8') as f:
    f.write(css)
print("Updated experiment-page.css")
