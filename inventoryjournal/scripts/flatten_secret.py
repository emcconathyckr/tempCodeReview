import json
import os
import sys


def merge_dicts(dict_list):
    return {k: v for d in dict_list for k, v in d.items()}


def flatten(prefix, input):
    if isinstance(input, dict):
        return sum(
            [flatten(prefix + key + ".", value) for key, value in input.items()], []
        )
    return [{prefix[:-1]: input}]


if __name__ == "__main__":
    file_name = sys.argv[1]
    file_path = os.path.join(os.path.relpath("./"), file_name)

    with open(file_path, "r+") as f:
        secret = json.load(f)

    with open(file_path, "w") as f:
        json.dump(merge_dicts(flatten("", secret)), f, indent=2)
