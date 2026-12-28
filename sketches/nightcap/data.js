const photos=[
  {
    "team": "JAX",
    "file": "JAX.png",
    "subject": "Trevor Lawrence",
    "opponent": "WAS",
    "year": 2022,
    "source": "https://commons.wikimedia.org/wiki/File:Trevor_Lawrence_vs_Commanders_2022.jpg",
    "credit": "Joe Glorioso / All-Pro Reels",
    "license": "CC BY-SA 2.0",
    "terms": "https://creativecommons.org/licenses/by-sa/2.0/",
    "change": "Cropped and resized",
    "kind": "action",
    "approved": true
  },
  {
    "team": "LV",
    "file": "LV.png",
    "subject": "Raiders rushing play",
    "opponent": "WAS",
    "year": 2025,
    "source": "https://commons.wikimedia.org/wiki/File:JG9_9756_(54841242599).jpg",
    "credit": "Joe Glorioso / All-Pro Reels",
    "license": "CC BY-SA 4.0",
    "terms": "https://creativecommons.org/licenses/by-sa/4.0/",
    "change": "Cropped and resized",
    "kind": "unit",
    "approved": true
  },
  {
    "team": "LAC",
    "file": "LAC.png",
    "subject": "Justin Herbert",
    "opponent": "WAS",
    "year": 2025,
    "source": "https://commons.wikimedia.org/wiki/File:Justin_Herbert_with_Chargers_2025.jpg",
    "credit": "Joe Glorioso / All-Pro Reels",
    "license": "CC BY-SA 4.0",
    "terms": "https://creativecommons.org/licenses/by-sa/4.0/",
    "change": "Cropped and resized",
    "kind": "action",
    "approved": true
  },
  {
    "team": "BAL",
    "file": "BAL.png",
    "subject": "Lamar Jackson",
    "opponent": "WAS",
    "year": 2021,
    "source": "https://commons.wikimedia.org/wiki/File:Lamar_Jackson_2021.jpg",
    "credit": "Joe Glorioso / All-Pro Reels",
    "license": "CC BY-SA 2.0",
    "terms": "https://creativecommons.org/licenses/by-sa/2.0/",
    "change": "Cropped and resized",
    "kind": "action",
    "approved": true
  }
]
;const recaps=["The Jacksonville Jaguars (11-4) outrushed the Dallas Cowboys (5-10) 177 yards to 78 in a 30-24 win. Trevor Lawrence completed 12 of 24 passes for 141 yards and two touchdowns but threw an interception. J.K. Dobbins ran for 79 yards on 13 carries. For the Cowboys, Dak Prescott completed 26 of 41 passes for 287 yards and three touchdowns but threw two interceptions. Javonte Williams ran for 42 yards on 11 carries. The Dallas Cowboys had already been eliminated from playoff contention. The Jacksonville Jaguars had already clinched the AFC South and a playoff spot.", "The Carolina Panthers (9-6) outrushed the Pittsburgh Steelers (8-6-1) 172 yards to 50 in a 16-6 win. Bryce Young completed 18 of 34 passes for 172 yards and a touchdown. Chuba Hubbard ran for 124 yards and a touchdown on 27 carries. Tetairoa McMillan had 117 receiving yards. For the Steelers, Will Howard completed 10 of 26 passes for 116 yards with four interceptions. Jaylen Warren ran for 23 yards on 13 carries. The Carolina Panthers had already clinched the NFC South and a playoff spot.", "The Tampa Bay Buccaneers (6-9) outrushed the Atlanta Falcons (4-11) 158 yards to 33 in a 26-9 win. Baker Mayfield completed 23 of 30 passes for 212 yards and a touchdown. Sean Tucker ran for 125 yards and a touchdown on 30 carries. For the Falcons, Daniel Jones completed 20 of 31 passes for 196 yards with an interception. Brian Robinson Jr. ran for 29 yards on 8 carries. The Atlanta Falcons had already been eliminated from playoff contention. The Tampa Bay Buccaneers had already been eliminated from playoff contention.", "The New Orleans Saints (5-10) beat the Arizona Cardinals (4-11) 41-16. Spencer Rattler completed 18 of 27 passes for 293 yards and three touchdowns. Audric Estime ran for 79 yards and two touchdowns on 15 carries. For the Cardinals, Carson Beck completed 15 of 32 passes for 146 yards with three interceptions. Tyler Allgeier ran for 71 yards and a touchdown on 10 carries. The New Orleans Saints had already been eliminated from playoff contention. The Arizona Cardinals had already been eliminated from playoff contention.", "The Baltimore Ravens (5-9-1) beat the Cleveland Browns (8-7) 23-20 in overtime. Jacoby Brissett completed 22 of 33 passes for 217 yards and a touchdown but threw an interception. Justice Hill ran for 102 yards and a touchdown on 16 carries. For the Browns, Shedeur Sanders completed 23 of 37 passes for 232 yards and a touchdown. Quinshon Judkins ran for 36 yards on 9 carries. The Baltimore Ravens had already been eliminated from playoff contention.", "The Los Angeles Chargers (3-12) beat the Miami Dolphins (1-14) 22-20. Justin Herbert completed 21 of 31 passes for 213 yards and a touchdown. Omarion Hampton ran for 73 yards on 23 carries. For the Dolphins, Malik Willis completed 17 of 30 passes for 233 yards with two interceptions. Ollie Gordon II ran for 62 yards and a touchdown on 16 carries. Caleb Douglas had 180 receiving yards. The Miami Dolphins had already been eliminated from playoff contention. The Los Angeles Chargers had already been eliminated from playoff contention.", "The New York Jets (6-9) shut out the New England Patriots (8-7) 34-0. Cade Klubnik completed 18 of 27 passes for 260 yards and two touchdowns. Braelon Allen ran for 105 yards and a touchdown on 20 carries. Garrett Wilson had 126 receiving yards. For the Patriots, Tommy DeVito completed 9 of 13 passes for 49 yards. Rhamondre Stevenson ran for 25 yards on 6 carries. The New York Jets were already out of the race for the AFC East. The New England Patriots were already out of the race for the AFC East.", "The Las Vegas Raiders (6-9) outrushed the Tennessee Titans (3-12) 146 yards to 66 in a 16-10 win. Fernando Mendoza completed 29 of 35 passes for 241 yards. Ashton Jeanty ran for 101 yards and a touchdown on 19 carries. For the Titans, Cam Ward completed 20 of 35 passes for 225 yards with an interception. Tony Pollard ran for 51 yards and a touchdown on 19 carries. Calvin Ridley had 101 receiving yards. The Las Vegas Raiders were already out of the race for the AFC West. The Tennessee Titans had already been eliminated from playoff contention.", "The Kansas City Chiefs (10-5) outrushed the San Francisco 49ers (13-2) 104 yards to 37 in a 20-9 win. Patrick Mahomes completed 23 of 35 passes for 196 yards and two touchdowns but threw an interception. Kenneth Walker III ran for 65 yards on 20 carries. For the 49ers, Brock Purdy completed 20 of 33 passes for 206 yards with two interceptions. Christian McCaffrey ran for 20 yards on 10 carries. The San Francisco 49ers had already clinched the NFC West and a playoff spot."]