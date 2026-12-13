window.GARDEN = {
  "stages": [
    "day",
    "night",
    "pool",
    "endless"
  ],
  "plants": {
    "sunbloom": {
      "cost": 40,
      "cooldown": 4000,
      "health": 90,
      "sun": 20,
      "interval": 8000
    },
    "seedcaster": {
      "cost": 90,
      "cooldown": 3000,
      "health": 110,
      "damage": 20,
      "interval": 1000
    },
    "barkshield": {
      "cost": 60,
      "cooldown": 6000,
      "health": 480
    },
    "frostvine": {
      "cost": 175,
      "cooldown": 5000,
      "health": 105,
      "damage": 12,
      "interval": 1000,
      "slow": 0.5,
      "duration": 4000
    },
    "rootmine": {
      "cost": 25,
      "cooldown": 7000,
      "health": 70,
      "damage": 180,
      "arm": 14000,
      "radius": 1
    },
    "emberbud": {
      "cost": 135,
      "cooldown": 12000,
      "health": 65,
      "damage": 260,
      "delay": 1100,
      "radius": 1
    },
    "sporecap": {
      "cost": 0,
      "cooldown": 2500,
      "health": 80,
      "damage": 15,
      "interval": 1250,
      "range": 3
    },
    "mooncap": {
      "cost": 35,
      "cooldown": 4000,
      "health": 90,
      "sun": 10,
      "mature_sun": 25,
      "interval": 8000,
      "mature": 120000
    },
    "gravevine": {
      "cost": 50,
      "cooldown": 4000,
      "health": 80
    },
    "wakebud": {
      "cost": 60,
      "cooldown": 5000,
      "health": 1
    },
    "floatleaf": {
      "cost": 20,
      "cooldown": 3000,
      "health": 80
    },
    "ironbark": {
      "cost": 110,
      "cooldown": 8500,
      "health": 620
    },
    "twinpod": {
      "cost": 100,
      "cooldown": 4000,
      "health": 140,
      "damage": 40,
      "interval": 1000
    },
    "burstpod": {
      "cost": 150,
      "cooldown": 5000,
      "health": 140,
      "damage": 55,
      "interval": 750
    }
  },
  "zombies": {
    "shambler": {
      "health": 100,
      "armor": 0,
      "speed": 0.37,
      "damage": 25,
      "interval": 1000
    },
    "scrapguard": {
      "health": 100,
      "armor": 90,
      "speed": 0.29,
      "damage": 30,
      "interval": 1000
    },
    "ironback": {
      "health": 130,
      "armor": 180,
      "speed": 0.21,
      "damage": 36,
      "interval": 1000
    },
    "vaulter": {
      "health": 120,
      "armor": 0,
      "speed": 0.48,
      "damage": 28,
      "interval": 1000,
      "vault": true
    },
    "diver": {
      "health": 95,
      "armor": 0,
      "speed": 0.36,
      "damage": 25,
      "interval": 1000,
      "dives": true
    },
    "reedjumper": {
      "health": 140,
      "armor": 0,
      "speed": 0.53,
      "damage": 32,
      "interval": 1000,
      "vault": true
    }
  },
  "times": {
    "day": [
      0,
      18000,
      36000
    ],
    "night": [
      0,
      62000,
      124000
    ],
    "pool": [
      0,
      20000,
      40000
    ],
    "endless": [
      0,
      18000,
      36000,
      54000,
      72000,
      90000,
      108000,
      126000,
      144000,
      162000
    ]
  },
  "target": "frostvine",
  "amendment": {
    "cost": 150,
    "slow": 0.6
  },
  "showModes": true,
  "initial": "classic"
};
