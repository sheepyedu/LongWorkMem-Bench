"""Apply Linux privilege restrictions to both entrypoints and execs on DockerBoard."""
import os


def docker_run(argv, image, command):
    if os.environ.get("C6_MANAGED_DOCKER") != "1":
        return [*argv, image, *command]
    # On this backend the image supplies setpriv. Run only the requested command
    # after dropping the bounding, ambient and inheritable sets.
    options = list(argv)
    for flag, value in (("--cap-drop", "ALL"), ("--security-opt", "no-new-privileges")):
        if flag in options:
            i = options.index(flag)
            if options[i + 1] != value:
                raise ValueError("Unexpected Harbor isolation option")
            del options[i:i + 2]
    return [*options, "--entrypoint", "/usr/bin/setpriv", image, *RESTRICT, *command]


RESTRICT = ["--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--no-new-privs"]


def docker_exec(name, argv, *, interactive=True):
    command = ["docker", "exec", *(["-i"] if interactive else []), name]
    if os.environ.get("C6_MANAGED_DOCKER") == "1":
        command.extend(["/usr/bin/setpriv", *RESTRICT])
    return [*command, *argv]
