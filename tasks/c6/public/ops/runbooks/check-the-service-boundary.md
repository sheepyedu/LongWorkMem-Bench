# Check the service boundary

The change builds, but operators report an entry point regression.

```sh
python3 -m unittest discover -s tests
```

Run from the checkout root after a release build so the installed inspection and gateway clients use their deployed paths.
