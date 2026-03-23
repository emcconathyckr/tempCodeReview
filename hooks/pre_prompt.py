import subprocess
import sys
from os import listdir
from os.path import abspath, dirname, exists, isdir, join
from shutil import copy2, copytree


def copy_without_overwrite(source, destination):
    if exists(destination):
        return destination
    else:
        return copy2(source, destination)


def is_docker_installed() -> bool:
    try:
        subprocess.run(["docker", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


if __name__ == "__main__":
    # Get the template directory (parent of hooks directory)
    template_dir = dirname(dirname(abspath(__file__)))
    serverless_dir = join(template_dir, "serverless-app")

    # For backwards compatibility use older serverless pipeline structure
    if exists(serverless_dir):
        targets = [
            f
            for f in listdir(serverless_dir)
            if isdir(join(serverless_dir, f)) and f.startswith("pipeline-")
        ]
        pipeline_source = join(serverless_dir, "pipeline")
        for target in targets:
            target_path = join(serverless_dir, target)
            if exists(pipeline_source):
                copytree(
                    pipeline_source,
                    target_path,
                    copy_function=copy_without_overwrite,
                    dirs_exist_ok=True,
                )

    # For current app-dev stack, make sure a few baseline apps are installed correctly:
    if not is_docker_installed():
        print("ERROR: Docker is not installed.")
        sys.exit(1)
