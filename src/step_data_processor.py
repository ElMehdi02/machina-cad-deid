
import re
from pathlib import Path


class STEPDataProcessor:
    """Conservative STEP DATA parser and validator."""

    
    
    ENTITY_PATTERN = re.compile(
        r"^\s*#(\d+)\s*=\s*(?:"
        r"([A-Za-z_][A-Za-z_0-9]*)\s*\("
        r"|\("
        r")",
        re.DOTALL,
    )


    def __init__(self):
        pass

    @staticmethod
    def split_statements(text):
        """Split STEP statements without splitting quoted text."""
        statements = []
        start = 0
        index = 0
        in_string = False
        in_comment = False

        while index < len(text):
            char = text[index]
            next_char = (
                text[index + 1]
                if index + 1 < len(text)
                else ""
            )

            if in_comment:
                if char == "*" and next_char == "/":
                    in_comment = False
                    index += 2
                    continue

            elif in_string:
                if char == "'":
                    if next_char == "'":
                        index += 2
                        continue
                    in_string = False

            elif char == "/" and next_char == "*":
                in_comment = True
                index += 2
                continue

            elif char == "'":
                in_string = True

            elif char == ";":
                statements.append(text[start:index + 1])
                start = index + 1

            index += 1

        if in_string or in_comment:
            raise ValueError(
                "Unterminated STEP string or comment."
            )

        if text[start:].strip():
            raise ValueError(
                "Incomplete STEP statement."
            )

        return statements

    @staticmethod
    def extract_strings(statement):
        """Extract STEP quoted strings, including escaped quotes."""
        strings = []
        index = 0
        in_comment = False

        while index < len(statement):
            if statement.startswith("/*", index):
                in_comment = True
                index += 2
                continue

            if in_comment:
                if statement.startswith("*/", index):
                    in_comment = False
                    index += 2
                else:
                    index += 1
                continue

            if statement[index] != "'":
                index += 1
                continue

            index += 1
            value = []

            while index < len(statement):
                if statement[index] == "'":
                    if (
                        index + 1 < len(statement)
                        and statement[index + 1] == "'"
                    ):
                        value.append("'")
                        index += 2
                        continue

                    index += 1
                    break

                value.append(statement[index])
                index += 1

            else:
                raise ValueError(
                    "Unterminated string."
                )

            strings.append("".join(value))

        return strings

    def parse(self, input_path):
        source = Path(input_path)

        if not source.is_file():
            raise FileNotFoundError(source)

        if source.suffix.lower() not in {".step", ".stp"}:
            raise ValueError("Not a STEP file.")

        content = source.read_text(encoding="latin-1")

        match = re.search(
            r"\bDATA\s*;(.*?)\bENDSEC\s*;",
            content,
            re.IGNORECASE | re.DOTALL,
        )

        if match is None:
            raise ValueError("Missing STEP DATA section.")

        data = match.group(1)
        statements = self.split_statements(data)

        entities = []
        seen_ids = set()

        for statement in statements:
            cleaned_start = re.sub(
                r"^\s*(?:/\*.*?\*/\s*)*",
                "",
                statement,
                flags=re.DOTALL,
            )

            entity_match = self.ENTITY_PATTERN.match(
                cleaned_start
            )

            if not entity_match:
                raise ValueError(
                    "Unsupported STEP DATA statement."
                )

            
            
            
            entity_id = int(entity_match.group(1))
            entity_type = (
                entity_match.group(2).upper()
                if entity_match.group(2)
                else "COMPLEX_ENTITY"
            )


            if entity_id in seen_ids:
                raise ValueError(
                    f"Duplicate entity ID: {entity_id}"
                )

            seen_ids.add(entity_id)

            strings = self.extract_strings(statement)

            entities.append({
                "id": entity_id,
                "type": entity_type,
                "strings": strings,
                "statement": statement,
            })

        return {
            "entity_count": len(entities),
            "entities": entities,
            "original_data": data,
        }
