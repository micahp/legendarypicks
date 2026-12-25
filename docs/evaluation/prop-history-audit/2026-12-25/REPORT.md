# Prop history audit · 2026-12-25

Source: https://legendarypicks.xyz. Leagues: nba, nfl, nhl. Finished slates 2026-12-13 to 2026-12-24. Today's board: 2026-12-25.
Rules: game start is the cutoff; a line counts only if last seen before it; each provider is judged alone; the main line is the two-sided line in the provider's last pregame capture closest to even odds. See `backend/audit_prop_history.py`.

## Answer

102369 of 116776 eligible provider quotes (88%) are usable as recorded pregame lines.

| Verdict | Units |
| --- | ---: |
| usable | 102369 |
| usable_push | 304 |
| after_cutoff_only | 3858 |
| ambiguous_line | 15 |
| overwritten_after_start | 3360 |
| void | 993 |
| unsettled | 5877 |
| no_start_time | 0 |

| League | Provider | Usable / eligible |
| --- | --- | ---: |
| nba | bovada | 79/5329 (1%) |
| nba | rotowire | 54374/57373 (95%) |
| nfl | bovada | 157/2226 (7%) |
| nfl | rotowire | 16925/18372 (92%) |
| nhl | bovada | 982/1155 (85%) |
| nhl | rotowire | 30156/32321 (93%) |

`unsettled` means no provider has a result for that player in that game, usually a player who did not play but was never voided.


## Lines last seen after the start

These rows were still on the board after the game began. The app settles them and counts them in history today.

| League | Provider | Rows | Last seen after start | Of those, settled | Last seen 30+ min after start |
| --- | --- | ---: | ---: | ---: | ---: |
| nba | bovada | 60011 | 51119 (85%) | 49963 | 20433 |
| nba | rotowire | 152930 | 0 (0%) | 0 | 0 |
| nfl | bovada | 29162 | 12706 (44%) | 12196 | 9714 |
| nfl | rotowire | 93332 | 0 (0%) | 0 | 0 |
| nhl | bovada | 2490 | 238 (10%) | 218 | 20 |
| nhl | rotowire | 66872 | 0 (0%) | 0 | 0 |

## Coverage by provider and market

Usable over eligible games. Age is minutes between the last pregame sighting and the start, so it is an upper bound on staleness only for the last capture.

| League | Provider | Market | Usable / eligible | After cutoff only | Overwritten after start | Ambiguous | Void | Unsettled | Pushes | Median age (min) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| nba | bovada | assists | 13/975 (1%) | 758 | 182 | 0 | 6 | 16 | 0 | 684.1 |
| nba | bovada | points | 0/1234 (0%) | 430 | 780 | 3 | 6 | 15 | 0 |  |
| nba | bovada | points_rebounds_assists | 26/991 (3%) | 250 | 694 | 0 | 6 | 15 | 0 | 25.5 |
| nba | bovada | rebounds | 0/1177 (0%) | 687 | 465 | 3 | 7 | 15 | 0 |  |
| nba | bovada | threes | 40/952 (4%) | 745 | 132 | 0 | 9 | 26 | 0 | 25.5 |
| nba | rotowire:betmgm-sb | assists | 770/801 (96%) | 0 | 0 | 0 | 11 | 20 | 0 | 54.3 |
| nba | rotowire:betmgm-sb | points | 1044/1089 (96%) | 0 | 0 | 0 | 15 | 30 | 0 | 54.3 |
| nba | rotowire:betmgm-sb | points_rebounds_assists | 752/784 (96%) | 0 | 0 | 0 | 12 | 20 | 0 | 54.3 |
| nba | rotowire:betmgm-sb | rebounds | 987/1029 (96%) | 0 | 0 | 0 | 13 | 29 | 0 | 54.3 |
| nba | rotowire:betmgm-sb | threes | 781/813 (96%) | 0 | 0 | 0 | 11 | 21 | 0 | 54.3 |
| nba | rotowire:betr | assists | 215/225 (96%) | 0 | 0 | 0 | 3 | 7 | 7 | 142.1 |
| nba | rotowire:betr | blocks | 33/34 (97%) | 0 | 0 | 0 | 0 | 1 | 0 | 54.3 |
| nba | rotowire:betr | points | 1078/1143 (94%) | 0 | 0 | 0 | 18 | 47 | 0 | 54.4 |
| nba | rotowire:betr | points_rebounds_assists | 801/850 (94%) | 0 | 0 | 0 | 13 | 36 | 0 | 54.3 |
| nba | rotowire:betr | rebounds | 503/533 (94%) | 0 | 0 | 0 | 7 | 23 | 14 | 111.2 |
| nba | rotowire:betr | steals | 38/41 (93%) | 0 | 0 | 0 | 2 | 1 | 0 | 67.8 |
| nba | rotowire:betr | threes | 204/216 (94%) | 0 | 0 | 0 | 2 | 10 | 6 | 82.7 |
| nba | rotowire:betrivers-sb | assists | 870/916 (95%) | 0 | 0 | 0 | 15 | 31 | 0 | 54.3 |
| nba | rotowire:betrivers-sb | points | 1112/1174 (95%) | 0 | 0 | 0 | 21 | 41 | 0 | 54.3 |
| nba | rotowire:betrivers-sb | points_rebounds_assists | 862/907 (95%) | 0 | 0 | 0 | 15 | 30 | 0 | 54.3 |
| nba | rotowire:betrivers-sb | rebounds | 1074/1133 (95%) | 0 | 0 | 0 | 20 | 39 | 0 | 54.3 |
| nba | rotowire:betrivers-sb | threes | 869/917 (95%) | 0 | 0 | 0 | 17 | 31 | 0 | 54.3 |
| nba | rotowire:caesars-sb | assists | 472/503 (94%) | 0 | 0 | 0 | 12 | 19 | 0 | 54.3 |
| nba | rotowire:caesars-sb | points | 1126/1190 (95%) | 0 | 0 | 0 | 21 | 43 | 0 | 54.3 |
| nba | rotowire:caesars-sb | points_rebounds_assists | 926/977 (95%) | 0 | 0 | 0 | 15 | 36 | 0 | 54.3 |
| nba | rotowire:caesars-sb | rebounds | 907/958 (95%) | 0 | 0 | 0 | 16 | 35 | 0 | 54.3 |
| nba | rotowire:caesars-sb | threes | 787/829 (95%) | 0 | 0 | 0 | 13 | 29 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | assists | 910/955 (95%) | 0 | 0 | 0 | 15 | 30 | 0 | 54.4 |
| nba | rotowire:draftkings-sb | blocks | 141/143 (99%) | 0 | 0 | 0 | 0 | 2 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | points | 1131/1193 (95%) | 0 | 0 | 0 | 21 | 41 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | points_rebounds_assists | 935/983 (95%) | 0 | 0 | 0 | 16 | 32 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | rebounds | 1081/1141 (95%) | 0 | 0 | 0 | 20 | 40 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | steals | 312/318 (98%) | 0 | 0 | 0 | 2 | 4 | 0 | 54.3 |
| nba | rotowire:draftkings-sb | threes | 907/957 (95%) | 0 | 0 | 0 | 17 | 33 | 0 | 54.3 |
| nba | rotowire:fanduel-sb | assists | 835/878 (95%) | 0 | 0 | 0 | 15 | 28 | 0 | 81.6 |
| nba | rotowire:fanduel-sb | blocks | 91/93 (98%) | 0 | 0 | 0 | 0 | 2 | 0 | 81.2 |
| nba | rotowire:fanduel-sb | points | 1129/1189 (95%) | 0 | 0 | 0 | 19 | 41 | 0 | 54.3 |
| nba | rotowire:fanduel-sb | points_rebounds_assists | 883/928 (95%) | 0 | 0 | 0 | 14 | 31 | 0 | 54.3 |
| nba | rotowire:fanduel-sb | rebounds | 1085/1144 (95%) | 0 | 0 | 0 | 19 | 40 | 0 | 54.3 |
| nba | rotowire:fanduel-sb | steals | 241/247 (98%) | 0 | 0 | 0 | 1 | 5 | 0 | 54.4 |
| nba | rotowire:fanduel-sb | threes | 858/904 (95%) | 0 | 0 | 0 | 15 | 31 | 0 | 54.3 |
| nba | rotowire:hardrock-sb | assists | 929/977 (95%) | 0 | 0 | 0 | 16 | 32 | 0 | 54.3 |
| nba | rotowire:hardrock-sb | blocks | 338/352 (96%) | 0 | 0 | 0 | 2 | 12 | 0 | 53.7 |
| nba | rotowire:hardrock-sb | points | 1131/1193 (95%) | 0 | 0 | 0 | 21 | 41 | 0 | 53.7 |
| nba | rotowire:hardrock-sb | points_rebounds_assists | 912/960 (95%) | 0 | 0 | 0 | 16 | 32 | 0 | 54.3 |
| nba | rotowire:hardrock-sb | rebounds | 1094/1155 (95%) | 0 | 0 | 0 | 20 | 41 | 0 | 53.7 |
| nba | rotowire:hardrock-sb | steals | 780/814 (96%) | 0 | 0 | 0 | 12 | 22 | 0 | 54.3 |
| nba | rotowire:hardrock-sb | threes | 913/964 (95%) | 0 | 0 | 0 | 17 | 34 | 0 | 53.7 |
| nba | rotowire:pick6 | assists | 235/242 (97%) | 0 | 0 | 0 | 3 | 4 | 0 | 171.2 |
| nba | rotowire:pick6 | blocks | 19/20 (95%) | 0 | 0 | 0 | 0 | 1 | 0 | 52.5 |
| nba | rotowire:pick6 | points | 712/743 (96%) | 0 | 0 | 0 | 11 | 20 | 0 | 81.6 |
| nba | rotowire:pick6 | points_rebounds_assists | 616/638 (97%) | 0 | 0 | 0 | 9 | 13 | 0 | 113.7 |
| nba | rotowire:pick6 | rebounds | 383/393 (97%) | 0 | 0 | 0 | 4 | 6 | 0 | 141.2 |
| nba | rotowire:pick6 | threes | 148/154 (96%) | 0 | 0 | 0 | 2 | 4 | 0 | 141.2 |
| nba | rotowire:prizepicks | assists | 581/615 (94%) | 0 | 0 | 0 | 10 | 24 | 41 | 82.5 |
| nba | rotowire:prizepicks | blocks | 232/249 (93%) | 0 | 0 | 0 | 8 | 9 | 0 | 338.2 |
| nba | rotowire:prizepicks | points | 1200/1280 (94%) | 0 | 0 | 1 | 24 | 55 | 7 | 54.3 |
| nba | rotowire:prizepicks | points_rebounds_assists | 1189/1271 (94%) | 0 | 0 | 4 | 24 | 54 | 0 | 54.3 |
| nba | rotowire:prizepicks | rebounds | 977/1036 (94%) | 0 | 0 | 0 | 17 | 42 | 40 | 81.6 |
| nba | rotowire:prizepicks | steals | 280/305 (92%) | 0 | 0 | 0 | 7 | 18 | 0 | 414.4 |
| nba | rotowire:prizepicks | threes | 442/471 (94%) | 0 | 0 | 0 | 9 | 20 | 11 | 143.7 |
| nba | rotowire:prizepicks | turnovers | 370/395 (94%) | 0 | 0 | 0 | 8 | 17 | 0 | 113.7 |
| nba | rotowire:rtsports | assists | 302/320 (94%) | 0 | 0 | 0 | 10 | 8 | 0 | 54.4 |
| nba | rotowire:rtsports | points | 692/731 (95%) | 0 | 0 | 0 | 13 | 26 | 0 | 54.3 |
| nba | rotowire:rtsports | points_rebounds_assists | 638/678 (94%) | 0 | 0 | 0 | 15 | 25 | 0 | 54.3 |
| nba | rotowire:rtsports | rebounds | 538/573 (94%) | 0 | 0 | 0 | 12 | 23 | 0 | 81.2 |
| nba | rotowire:rtsports | threes | 136/145 (94%) | 0 | 0 | 0 | 4 | 5 | 0 | 81.2 |
| nba | rotowire:sleeper | assists | 975/1029 (95%) | 0 | 0 | 0 | 17 | 37 | 0 | 54.3 |
| nba | rotowire:sleeper | blocks | 360/375 (96%) | 0 | 0 | 0 | 2 | 13 | 0 | 53.7 |
| nba | rotowire:sleeper | points | 1164/1238 (94%) | 0 | 0 | 0 | 23 | 51 | 0 | 54.3 |
| nba | rotowire:sleeper | points_rebounds_assists | 1022/1082 (94%) | 0 | 0 | 0 | 18 | 42 | 0 | 54.3 |
| nba | rotowire:sleeper | rebounds | 1128/1197 (94%) | 0 | 0 | 0 | 21 | 48 | 0 | 54.3 |
| nba | rotowire:sleeper | steals | 796/836 (95%) | 0 | 0 | 0 | 13 | 27 | 0 | 54.3 |
| nba | rotowire:sleeper | threes | 979/1042 (94%) | 0 | 0 | 0 | 20 | 43 | 0 | 54.3 |
| nba | rotowire:underdog | assists | 671/713 (94%) | 0 | 0 | 0 | 13 | 29 | 0 | 54.3 |
| nba | rotowire:underdog | blocks | 87/94 (93%) | 0 | 0 | 0 | 0 | 7 | 0 | 81.6 |
| nba | rotowire:underdog | points | 1186/1265 (94%) | 0 | 0 | 0 | 24 | 55 | 0 | 54.3 |
| nba | rotowire:underdog | points_rebounds_assists | 1199/1277 (94%) | 0 | 0 | 0 | 24 | 54 | 0 | 54.3 |
| nba | rotowire:underdog | rebounds | 1163/1238 (94%) | 0 | 0 | 0 | 22 | 53 | 0 | 54.3 |
| nba | rotowire:underdog | threes | 1083/1153 (94%) | 0 | 0 | 0 | 21 | 49 | 0 | 54.3 |
| nfl | bovada | longest_pass_completion | 0/61 (0%) | 15 | 32 | 0 | 0 | 14 | 0 |  |
| nfl | bovada | longest_reception | 87/372 (23%) | 52 | 224 | 0 | 0 | 9 | 0 | 15.5 |
| nfl | bovada | longest_rushing_attempt | 36/145 (25%) | 43 | 61 | 0 | 0 | 5 | 0 | 19.7 |
| nfl | bovada | passing_yards | 0/63 (0%) | 1 | 62 | 0 | 0 | 0 | 0 |  |
| nfl | bovada | receiving_yards | 5/477 (1%) | 86 | 372 | 2 | 0 | 12 | 0 | 9.1 |
| nfl | bovada | receptions | 10/455 (2%) | 368 | 63 | 0 | 0 | 14 | 0 | 19.8 |
| nfl | bovada | rushing_yards | 3/208 (1%) | 24 | 176 | 1 | 0 | 4 | 0 | 19.8 |
| nfl | bovada | total_completions | 0/60 (0%) | 19 | 29 | 0 | 0 | 12 | 0 |  |
| nfl | bovada | total_interceptions_thrown | 0/62 (0%) | 46 | 2 | 0 | 0 | 14 | 0 |  |
| nfl | bovada | total_passing_attempts | 12/60 (20%) | 16 | 32 | 0 | 0 | 0 | 0 | 12.6 |
| nfl | bovada | total_passing_touchdowns | 0/63 (0%) | 62 | 1 | 0 | 0 | 0 | 0 |  |
| nfl | bovada | total_rush_attempts | 4/200 (2%) | 146 | 44 | 0 | 0 | 6 | 0 | 19.8 |
| nfl | rotowire:betmgm-sb | interceptions_thrown | 60/60 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 73.7 |
| nfl | rotowire:betmgm-sb | kicking_points | 38/38 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 48.7 |
| nfl | rotowire:betmgm-sb | pass_attempts | 59/59 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | pass_completions | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | passing_rushing_yards | 58/58 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 71.1 |
| nfl | rotowire:betmgm-sb | passing_touchdowns | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | passing_yards | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | receiving_yards | 369/399 (92%) | 0 | 0 | 0 | 0 | 30 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | receptions | 353/382 (92%) | 0 | 0 | 0 | 0 | 29 | 0 | 68.4 |
| nfl | rotowire:betmgm-sb | rush_attempts | 64/67 (96%) | 0 | 0 | 0 | 0 | 3 | 0 | 74.1 |
| nfl | rotowire:betmgm-sb | rushing_receiving_yards | 81/85 (95%) | 0 | 0 | 0 | 0 | 4 | 0 | 73.7 |
| nfl | rotowire:betmgm-sb | rushing_yards | 164/171 (96%) | 0 | 0 | 0 | 0 | 7 | 0 | 73.7 |
| nfl | rotowire:betr | interceptions_thrown | 31/31 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 353.0 |
| nfl | rotowire:betr | kicking_points | 44/46 (96%) | 0 | 0 | 0 | 0 | 2 | 0 | 353.0 |
| nfl | rotowire:betr | pass_attempts | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 74.5 |
| nfl | rotowire:betr | pass_completions | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 129.4 |
| nfl | rotowire:betr | passing_rushing_yards | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:betr | passing_yards | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:betr | receiving_yards | 382/419 (91%) | 0 | 0 | 0 | 0 | 37 | 0 | 68.4 |
| nfl | rotowire:betr | receptions | 186/200 (93%) | 0 | 0 | 0 | 0 | 14 | 7 | 233.3 |
| nfl | rotowire:betr | rush_attempts | 85/87 (98%) | 0 | 0 | 0 | 0 | 2 | 0 | 177.3 |
| nfl | rotowire:betr | rushing_receiving_yards | 116/124 (94%) | 0 | 0 | 0 | 0 | 8 | 0 | 68.4 |
| nfl | rotowire:betr | rushing_yards | 190/200 (95%) | 0 | 0 | 0 | 0 | 10 | 0 | 68.4 |
| nfl | rotowire:betrivers-sb | interceptions_thrown | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:betrivers-sb | passing_rushing_yards | 50/50 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 71.1 |
| nfl | rotowire:betrivers-sb | passing_touchdowns | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:betrivers-sb | passing_yards | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:betrivers-sb | receiving_yards | 324/349 (93%) | 0 | 0 | 0 | 0 | 25 | 0 | 68.4 |
| nfl | rotowire:betrivers-sb | rushing_receiving_yards | 77/79 (97%) | 0 | 0 | 0 | 0 | 2 | 0 | 29.0 |
| nfl | rotowire:betrivers-sb | rushing_yards | 152/156 (97%) | 0 | 0 | 0 | 0 | 4 | 0 | 71.1 |
| nfl | rotowire:caesars-sb | interceptions_thrown | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | kicking_points | 58/60 (97%) | 0 | 0 | 0 | 0 | 2 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | pass_attempts | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | pass_completions | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | passing_rushing_yards | 61/61 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | passing_touchdowns | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | passing_yards | 63/64 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | receiving_yards | 376/412 (91%) | 0 | 0 | 0 | 0 | 36 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | receptions | 377/413 (91%) | 0 | 0 | 0 | 0 | 36 | 0 | 68.4 |
| nfl | rotowire:caesars-sb | rush_attempts | 111/116 (96%) | 0 | 0 | 0 | 0 | 5 | 0 | 29.0 |
| nfl | rotowire:caesars-sb | rushing_receiving_yards | 96/101 (95%) | 0 | 0 | 0 | 0 | 5 | 0 | 71.1 |
| nfl | rotowire:caesars-sb | rushing_yards | 187/196 (95%) | 0 | 0 | 0 | 0 | 9 | 0 | 73.7 |
| nfl | rotowire:draftkings-sb | interceptions_thrown | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | kicking_points | 59/62 (95%) | 0 | 0 | 0 | 0 | 3 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | pass_attempts | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | pass_completions | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | passing_rushing_yards | 61/61 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | passing_touchdowns | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | passing_yards | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | receiving_yards | 377/413 (91%) | 0 | 0 | 0 | 0 | 36 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | receptions | 376/412 (91%) | 0 | 0 | 0 | 0 | 36 | 0 | 68.4 |
| nfl | rotowire:draftkings-sb | rush_attempts | 111/117 (95%) | 0 | 0 | 0 | 0 | 6 | 0 | 29.0 |
| nfl | rotowire:draftkings-sb | rushing_receiving_yards | 93/98 (95%) | 0 | 0 | 0 | 0 | 5 | 0 | 73.7 |
| nfl | rotowire:draftkings-sb | rushing_yards | 189/198 (95%) | 0 | 0 | 0 | 0 | 9 | 0 | 73.7 |
| nfl | rotowire:draftkings-sb | sacks | 108/114 (95%) | 0 | 0 | 0 | 0 | 6 | 0 | 29.0 |
| nfl | rotowire:fanduel-sb | passing_touchdowns | 63/64 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:fanduel-sb | passing_yards | 63/64 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:fanduel-sb | receiving_yards | 377/410 (92%) | 0 | 0 | 0 | 0 | 33 | 0 | 68.4 |
| nfl | rotowire:fanduel-sb | receptions | 376/409 (92%) | 0 | 0 | 0 | 0 | 33 | 0 | 68.4 |
| nfl | rotowire:fanduel-sb | rushing_receiving_yards | 96/99 (97%) | 0 | 0 | 0 | 0 | 3 | 0 | 71.1 |
| nfl | rotowire:fanduel-sb | rushing_yards | 189/196 (96%) | 0 | 0 | 0 | 0 | 7 | 0 | 73.7 |
| nfl | rotowire:hardrock-sb | interceptions_thrown | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | pass_attempts | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | pass_completions | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | passing_rushing_yards | 61/61 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | passing_touchdowns | 58/59 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 187.3 |
| nfl | rotowire:hardrock-sb | passing_yards | 63/64 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | receiving_yards | 376/410 (92%) | 0 | 0 | 0 | 0 | 34 | 0 | 68.4 |
| nfl | rotowire:hardrock-sb | receptions | 340/369 (92%) | 0 | 0 | 0 | 0 | 29 | 0 | 41.6 |
| nfl | rotowire:hardrock-sb | rush_attempts | 107/113 (95%) | 0 | 0 | 0 | 0 | 6 | 0 | 29.0 |
| nfl | rotowire:hardrock-sb | rushing_receiving_yards | 96/100 (96%) | 0 | 0 | 0 | 0 | 4 | 0 | 71.1 |
| nfl | rotowire:hardrock-sb | rushing_yards | 189/198 (95%) | 0 | 0 | 0 | 0 | 9 | 0 | 73.7 |
| nfl | rotowire:hardrock-sb | sacks | 244/265 (92%) | 0 | 0 | 0 | 0 | 21 | 12 | 74.5 |
| nfl | rotowire:pick6 | field_goals_made | 19/20 (95%) | 0 | 0 | 0 | 0 | 1 | 0 | 74.5 |
| nfl | rotowire:pick6 | interceptions_thrown | 34/34 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 353.0 |
| nfl | rotowire:pick6 | pass_attempts | 58/58 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 430.5 |
| nfl | rotowire:pick6 | pass_completions | 60/60 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 308.7 |
| nfl | rotowire:pick6 | passing_rushing_yards | 60/60 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 71.1 |
| nfl | rotowire:pick6 | passing_yards | 62/62 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:pick6 | receiving_yards | 372/399 (93%) | 0 | 0 | 0 | 0 | 27 | 0 | 68.4 |
| nfl | rotowire:pick6 | receptions | 164/174 (94%) | 0 | 0 | 0 | 0 | 10 | 0 | 1111.7 |
| nfl | rotowire:pick6 | rush_attempts | 80/83 (96%) | 0 | 0 | 0 | 0 | 3 | 0 | 513.4 |
| nfl | rotowire:pick6 | rushing_receiving_yards | 91/95 (96%) | 0 | 0 | 0 | 0 | 4 | 0 | 73.7 |
| nfl | rotowire:pick6 | rushing_yards | 184/191 (96%) | 0 | 0 | 0 | 0 | 7 | 0 | 73.7 |
| nfl | rotowire:prizepicks | field_goals_made | 27/30 (90%) | 0 | 0 | 0 | 0 | 3 | 0 | 174.3 |
| nfl | rotowire:prizepicks | interceptions_thrown | 39/39 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 353.0 |
| nfl | rotowire:prizepicks | kicking_points | 58/61 (95%) | 0 | 0 | 0 | 0 | 3 | 1 | 71.5 |
| nfl | rotowire:prizepicks | pass_attempts | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 1 | 68.4 |
| nfl | rotowire:prizepicks | pass_completions | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 1 | 68.4 |
| nfl | rotowire:prizepicks | passing_rushing_yards | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:prizepicks | passing_touchdowns | 25/26 (96%) | 0 | 0 | 0 | 0 | 1 | 2 | 353.0 |
| nfl | rotowire:prizepicks | passing_yards | 63/64 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:prizepicks | receiving_yards | 430/485 (89%) | 0 | 0 | 0 | 0 | 55 | 0 | 68.4 |
| nfl | rotowire:prizepicks | receptions | 292/326 (90%) | 0 | 0 | 0 | 0 | 34 | 20 | 233.8 |
| nfl | rotowire:prizepicks | rush_attempts | 148/159 (93%) | 0 | 0 | 0 | 0 | 11 | 6 | 129.4 |
| nfl | rotowire:prizepicks | rushing_receiving_touchdowns | 0/21 (0%) | 0 | 0 | 0 | 0 | 21 | 0 |  |
| nfl | rotowire:prizepicks | rushing_receiving_yards | 96/101 (95%) | 0 | 0 | 0 | 0 | 5 | 0 | 71.1 |
| nfl | rotowire:prizepicks | rushing_yards | 204/222 (92%) | 0 | 0 | 1 | 0 | 17 | 0 | 71.1 |
| nfl | rotowire:prizepicks | sacks | 25/26 (96%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:prizepicks | targets | 355/384 (92%) | 0 | 0 | 0 | 0 | 29 | 24 | 68.4 |
| nfl | rotowire:sleeper | extra_points_made | 0/63 (0%) | 0 | 0 | 0 | 0 | 63 | 0 |  |
| nfl | rotowire:sleeper | field_goals_made | 59/63 (94%) | 0 | 0 | 0 | 0 | 4 | 0 | 68.4 |
| nfl | rotowire:sleeper | interceptions_thrown | 50/50 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:sleeper | kicking_points | 59/63 (94%) | 0 | 0 | 0 | 0 | 4 | 0 | 68.4 |
| nfl | rotowire:sleeper | pass_attempts | 50/50 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:sleeper | pass_completions | 50/50 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:sleeper | passing_rushing_yards | 32/32 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 68.4 |
| nfl | rotowire:sleeper | passing_touchdowns | 50/51 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:sleeper | passing_yards | 50/51 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:sleeper | receiving_yards | 334/367 (91%) | 0 | 0 | 0 | 0 | 33 | 0 | 68.4 |
| nfl | rotowire:sleeper | receptions | 350/384 (91%) | 0 | 0 | 0 | 0 | 34 | 0 | 68.4 |
| nfl | rotowire:sleeper | rush_attempts | 101/106 (95%) | 0 | 0 | 0 | 0 | 5 | 0 | 68.4 |
| nfl | rotowire:sleeper | rushing_receiving_yards | 76/80 (95%) | 0 | 0 | 0 | 0 | 4 | 0 | 68.4 |
| nfl | rotowire:sleeper | rushing_yards | 139/146 (95%) | 0 | 0 | 0 | 0 | 7 | 0 | 73.7 |
| nfl | rotowire:sleeper | sacks | 144/151 (95%) | 0 | 0 | 0 | 0 | 7 | 6 | 73.7 |
| nfl | rotowire:sleeper | total_touchdowns | 207/222 (93%) | 0 | 0 | 0 | 0 | 15 | 0 | 74.5 |
| nfl | rotowire:underdog | extra_points_made | 0/63 (0%) | 0 | 0 | 0 | 0 | 63 | 0 |  |
| nfl | rotowire:underdog | field_goals_made | 59/63 (94%) | 0 | 0 | 0 | 0 | 4 | 0 | 68.4 |
| nfl | rotowire:underdog | interceptions_thrown | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 71.1 |
| nfl | rotowire:underdog | kicking_points | 59/63 (94%) | 0 | 0 | 0 | 0 | 4 | 0 | 68.4 |
| nfl | rotowire:underdog | pass_attempts | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 71.1 |
| nfl | rotowire:underdog | pass_completions | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:underdog | passing_rushing_yards | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 68.4 |
| nfl | rotowire:underdog | passing_touchdowns | 62/63 (98%) | 0 | 0 | 0 | 0 | 1 | 0 | 71.1 |
| nfl | rotowire:underdog | passing_yards | 62/65 (95%) | 0 | 0 | 0 | 0 | 3 | 0 | 68.4 |
| nfl | rotowire:underdog | receiving_yards | 449/503 (89%) | 0 | 0 | 0 | 0 | 54 | 0 | 68.4 |
| nfl | rotowire:underdog | receptions | 449/503 (89%) | 0 | 0 | 0 | 0 | 54 | 0 | 73.7 |
| nfl | rotowire:underdog | rush_attempts | 191/205 (93%) | 0 | 0 | 0 | 0 | 14 | 0 | 68.4 |
| nfl | rotowire:underdog | rushing_receiving_touchdowns | 0/172 (0%) | 0 | 0 | 0 | 0 | 172 | 0 |  |
| nfl | rotowire:underdog | rushing_receiving_yards | 128/139 (92%) | 0 | 0 | 0 | 0 | 11 | 0 | 68.4 |
| nfl | rotowire:underdog | rushing_yards | 192/207 (93%) | 0 | 0 | 0 | 0 | 15 | 0 | 73.7 |
| nfl | rotowire:underdog | sacks | 210/228 (92%) | 0 | 0 | 0 | 0 | 18 | 8 | 74.5 |
| nfl | rotowire:underdog | targets | 232/254 (91%) | 0 | 0 | 0 | 0 | 22 | 0 | 68.4 |
| nhl | bovada | saves | 115/141 (82%) | 10 | 4 | 0 | 0 | 12 | 0 | 4.8 |
| nhl | bovada | shots | 867/1014 (86%) | 100 | 5 | 0 | 0 | 42 | 0 | 4.8 |
| nhl | rotowire:betmgm-sb | assists | 1073/1150 (93%) | 0 | 0 | 0 | 0 | 77 | 0 | 154.3 |
| nhl | rotowire:betmgm-sb | points | 1149/1231 (93%) | 0 | 0 | 0 | 0 | 82 | 0 | 155.4 |
| nhl | rotowire:betmgm-sb | shots | 1132/1213 (93%) | 0 | 0 | 0 | 0 | 81 | 0 | 155.4 |
| nhl | rotowire:betr | assists | 98/101 (97%) | 0 | 0 | 0 | 0 | 3 | 0 | 362.6 |
| nhl | rotowire:betr | blocked_shots | 44/47 (94%) | 0 | 0 | 0 | 0 | 3 | 0 | 169.4 |
| nhl | rotowire:betr | points | 191/203 (94%) | 0 | 0 | 0 | 0 | 12 | 0 | 261.2 |
| nhl | rotowire:betr | saves | 107/119 (90%) | 0 | 0 | 0 | 0 | 12 | 0 | 124.3 |
| nhl | rotowire:betr | shots | 269/281 (96%) | 0 | 0 | 0 | 0 | 12 | 0 | 361.9 |
| nhl | rotowire:betrivers-sb | assists | 902/955 (94%) | 0 | 0 | 0 | 0 | 53 | 0 | 155.4 |
| nhl | rotowire:caesars-sb | assists | 1194/1271 (94%) | 0 | 0 | 0 | 0 | 77 | 0 | 151.2 |
| nhl | rotowire:caesars-sb | points | 1244/1329 (94%) | 0 | 0 | 0 | 0 | 85 | 0 | 151.6 |
| nhl | rotowire:caesars-sb | saves | 113/123 (92%) | 0 | 0 | 0 | 0 | 10 | 0 | 124.4 |
| nhl | rotowire:caesars-sb | shots | 1135/1202 (94%) | 0 | 0 | 0 | 0 | 67 | 0 | 151.6 |
| nhl | rotowire:draftkings-sb | assists | 1207/1286 (94%) | 0 | 0 | 0 | 0 | 79 | 0 | 151.2 |
| nhl | rotowire:draftkings-sb | points | 1206/1285 (94%) | 0 | 0 | 0 | 0 | 79 | 0 | 151.2 |
| nhl | rotowire:draftkings-sb | saves | 111/120 (92%) | 0 | 0 | 0 | 0 | 9 | 0 | 124.3 |
| nhl | rotowire:draftkings-sb | shots | 1124/1191 (94%) | 0 | 0 | 0 | 0 | 67 | 0 | 151.6 |
| nhl | rotowire:fanduel-sb | saves | 110/121 (91%) | 0 | 0 | 0 | 0 | 11 | 0 | 151.6 |
| nhl | rotowire:fanduel-sb | shots | 442/466 (95%) | 0 | 0 | 0 | 0 | 24 | 0 | 183.4 |
| nhl | rotowire:hardrock-sb | assists | 1178/1256 (94%) | 0 | 0 | 0 | 0 | 78 | 0 | 151.6 |
| nhl | rotowire:hardrock-sb | points | 1179/1259 (94%) | 0 | 0 | 0 | 0 | 80 | 0 | 151.6 |
| nhl | rotowire:hardrock-sb | saves | 111/119 (93%) | 0 | 0 | 0 | 0 | 8 | 0 | 124.3 |
| nhl | rotowire:hardrock-sb | shots | 1131/1200 (94%) | 0 | 0 | 0 | 0 | 69 | 0 | 151.6 |
| nhl | rotowire:pick6 | assists | 84/86 (98%) | 0 | 0 | 0 | 0 | 2 | 0 | 362.1 |
| nhl | rotowire:pick6 | points | 171/184 (93%) | 0 | 0 | 0 | 0 | 13 | 0 | 301.9 |
| nhl | rotowire:pick6 | saves | 38/40 (95%) | 0 | 0 | 0 | 0 | 2 | 0 | 155.4 |
| nhl | rotowire:pick6 | shots | 220/235 (94%) | 0 | 0 | 0 | 0 | 15 | 0 | 242.3 |
| nhl | rotowire:prizepicks | assists | 168/175 (96%) | 0 | 0 | 0 | 0 | 7 | 0 | 268.5 |
| nhl | rotowire:prizepicks | blocked_shots | 163/178 (92%) | 0 | 0 | 0 | 0 | 15 | 0 | 154.3 |
| nhl | rotowire:prizepicks | faceoffs_won | 91/98 (93%) | 0 | 0 | 0 | 0 | 7 | 8 | 164.3 |
| nhl | rotowire:prizepicks | goals_allowed | 73/83 (88%) | 0 | 0 | 0 | 0 | 10 | 0 | 154.5 |
| nhl | rotowire:prizepicks | hits | 363/423 (86%) | 0 | 0 | 0 | 0 | 60 | 15 | 154.3 |
| nhl | rotowire:prizepicks | plus_minus | 208/221 (94%) | 0 | 0 | 0 | 0 | 13 | 0 | 183.4 |
| nhl | rotowire:prizepicks | points | 388/416 (93%) | 0 | 0 | 0 | 0 | 28 | 0 | 362.3 |
| nhl | rotowire:prizepicks | saves | 117/135 (87%) | 0 | 0 | 0 | 0 | 18 | 1 | 151.2 |
| nhl | rotowire:prizepicks | shots | 817/870 (94%) | 0 | 0 | 0 | 0 | 53 | 65 | 261.2 |
| nhl | rotowire:prizepicks | time_on_ice | 223/245 (91%) | 0 | 0 | 0 | 0 | 22 | 1 | 154.3 |
| nhl | rotowire:sleeper | assists | 1141/1222 (93%) | 0 | 0 | 0 | 0 | 81 | 0 | 151.6 |
| nhl | rotowire:sleeper | blocked_shots | 49/49 (100%) | 0 | 0 | 0 | 0 | 0 | 0 | 151.2 |
| nhl | rotowire:sleeper | faceoffs_won | 86/94 (91%) | 0 | 0 | 0 | 0 | 8 | 0 | 183.6 |
| nhl | rotowire:sleeper | goals | 572/612 (93%) | 0 | 0 | 0 | 0 | 40 | 0 | 209.2 |
| nhl | rotowire:sleeper | hits | 413/452 (91%) | 0 | 0 | 0 | 0 | 39 | 0 | 123.4 |
| nhl | rotowire:sleeper | points | 1235/1326 (93%) | 0 | 0 | 0 | 0 | 91 | 0 | 151.6 |
| nhl | rotowire:sleeper | saves | 114/132 (86%) | 0 | 0 | 0 | 0 | 18 | 0 | 151.4 |
| nhl | rotowire:sleeper | shots | 1154/1229 (94%) | 0 | 0 | 0 | 0 | 75 | 0 | 154.3 |
| nhl | rotowire:underdog | assists | 1188/1272 (93%) | 0 | 0 | 0 | 0 | 84 | 0 | 151.6 |
| nhl | rotowire:underdog | blocked_shots | 78/79 (99%) | 0 | 0 | 0 | 0 | 1 | 0 | 95.4 |
| nhl | rotowire:underdog | goals | 883/950 (93%) | 0 | 0 | 0 | 0 | 67 | 0 | 164.3 |
| nhl | rotowire:underdog | goals_allowed | 114/130 (88%) | 0 | 0 | 0 | 0 | 16 | 0 | 124.3 |
| nhl | rotowire:underdog | plus_minus | 1121/1242 (90%) | 0 | 0 | 0 | 0 | 121 | 0 | 155.4 |
| nhl | rotowire:underdog | points | 1168/1253 (93%) | 0 | 0 | 0 | 0 | 85 | 0 | 151.6 |
| nhl | rotowire:underdog | saves | 114/133 (86%) | 0 | 0 | 0 | 0 | 19 | 0 | 124.3 |
| nhl | rotowire:underdog | shots | 1133/1209 (94%) | 0 | 0 | 0 | 0 | 76 | 0 | 155.4 |

Cells with fewer than 20 eligible games are in the JSON only.

## Freshness of usable quotes

| Last seen before start | Units |
| --- | ---: |
| 0-30 min | 30391 |
| 30 min-2 h | 29970 |
| 2-6 h | 30035 |
| 6-24 h | 11521 |
| over 24 h | 756 |

## Same player, game and market graded two ways

0 conflicts.

## Settled values against published game logs

Checked 110 props from today's board, spread across leagues. 464 games agree, 4 disagree (0 would change the over/under result), 0 have no published log. 1 games the player played inside the window have no usable quote from that provider.
- Victor Wembanyama rebounds on 2026-12-13: settled 15.0, log now says 16.0 (line 12.5).
- Austin Reaves points rebounds assists on 2026-12-18: settled 50.0, log now says 49.0 (line 33.5).
- Austin Reaves rebounds on 2026-12-18: settled 7.0, log now says 6.0 (line 3.5).
- Bam Adebayo steals on 2026-12-20: settled 2.0, log now says 3.0 (line 1.5).

10 props could not be checked because the chart has no published log for the market: kicking_points (3), passing_touchdowns (3), sacks (2), interceptions_thrown (2).

## Both views on today's board

Provider fixed in advance: `rotowire:draftkings-sb`. Same past games in both views. A missing past quote is counted, never filled with today's line. 438 props on today's board have at least 2 usable past games.

| League | Player | Market | Today | Past usable / eligible | vs recorded line (O-U-P) | vs today's line (O-U-P) | Games where they differ |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| nba | Stephon Castle | points_rebounds_assists | 28.5 | 7/7 | 1-6-0 | 6-1-0 | 5 |
| nba | Stephon Castle | points | 15.5 | 7/7 | 3-4-0 | 5-2-0 | 2 |
| nba | Julian Champagnie | points | 10.5 | 7/7 | 3-4-0 | 3-4-0 | 0 |
| nba | Julian Champagnie | rebounds | 5.5 | 7/7 | 4-3-0 | 4-3-0 | 0 |
| nba | Julian Champagnie | threes | 2.5 | 7/7 | 2-5-0 | 2-5-0 | 0 |
| nba | Stephon Castle | assists | 7.5 | 7/7 | 4-3-0 | 4-3-0 | 0 |
| nba | Stephon Castle | rebounds | 4.5 | 7/7 | 2-5-0 | 2-5-0 | 0 |
| nba | Stephon Castle | threes | 1.5 | 7/7 | 5-2-0 | 5-2-0 | 0 |
| nba | Brandin Podziemski | steals | 0.5 | 6/6 | 1-5-0 | 4-2-0 | 3 |
| nba | Devin Vassell | points_rebounds_assists | 17.5 | 6/6 | 1-5-0 | 4-2-0 | 3 |
| nba | Bam Adebayo | points_rebounds_assists | 30.5 | 6/6 | 3-3-0 | 5-1-0 | 2 |
| nba | Devin Vassell | points | 11.5 | 6/6 | 2-4-0 | 4-2-0 | 2 |
| nba | Devin Vassell | threes | 1.5 | 6/6 | 2-4-0 | 4-2-0 | 2 |
| nba | Giannis Antetokounmpo | points | 26.5 | 6/6 | 2-4-0 | 4-2-0 | 2 |
| nba | Stephon Castle | steals | 0.5 | 6/6 | 4-2-0 | 6-0-0 | 2 |
| nba | Victor Wembanyama | rebounds | 11.5 | 6/6 | 4-2-0 | 6-0-0 | 2 |
| nba | Victor Wembanyama | threes | 1.5 | 6/6 | 2-4-0 | 4-2-0 | 2 |
| nba | Austin Reaves | assists | 6.5 | 6/6 | 4-2-0 | 3-3-0 | 1 |
| nba | Bam Adebayo | points | 17.5 | 6/6 | 4-2-0 | 5-1-0 | 1 |
| nba | Brandin Podziemski | points_rebounds_assists | 25.5 | 6/6 | 4-2-0 | 3-3-0 | 1 |
| nba | Brandin Podziemski | threes | 2.5 | 6/6 | 4-2-0 | 3-3-0 | 1 |
| nba | Devin Vassell | assists | 2.5 | 6/6 | 2-4-0 | 3-3-0 | 1 |
| nba | Jared McCain | points_rebounds_assists | 20.5 | 6/6 | 4-2-0 | 5-1-0 | 1 |
| nba | Julian Champagnie | points_rebounds_assists | 17.5 | 6/6 | 3-3-0 | 4-2-0 | 1 |
| nba | Klay Thompson | points | 13.5 | 6/6 | 3-3-0 | 4-2-0 | 1 |
| nba | Klay Thompson | points_rebounds_assists | 17.5 | 6/6 | 3-3-0 | 4-2-0 | 1 |
| nba | Shai Gilgeous-Alexander | assists | 4.5 | 6/6 | 1-5-0 | 2-4-0 | 1 |
| nba | Shai Gilgeous-Alexander | points | 32.5 | 6/6 | 2-4-0 | 1-5-0 | 1 |
| nba | Walker Kessler | points | 12.5 | 6/6 | 2-4-0 | 1-5-0 | 1 |
| nba | Aday Mara | points | 13.5 | 6/6 | 4-2-0 | 4-2-0 | 0 |
| nba | Aday Mara | points_rebounds_assists | 24.5 | 6/6 | 4-2-0 | 4-2-0 | 0 |
| nba | Aday Mara | rebounds | 8.5 | 6/6 | 1-5-0 | 1-5-0 | 0 |
| nba | Austin Reaves | points | 28.5 | 6/6 | 3-3-0 | 3-3-0 | 0 |
| nba | Austin Reaves | points_rebounds_assists | 40.5 | 6/6 | 3-3-0 | 3-3-0 | 0 |
| nba | Austin Reaves | rebounds | 4.5 | 6/6 | 2-4-0 | 2-4-0 | 0 |
| nba | Austin Reaves | threes | 2.5 | 6/6 | 3-3-0 | 3-3-0 | 0 |
| nba | Bam Adebayo | assists | 3.5 | 6/6 | 2-4-0 | 2-4-0 | 0 |
| nba | Bam Adebayo | rebounds | 8.5 | 6/6 | 2-4-0 | 2-4-0 | 0 |
| nba | Bam Adebayo | steals | 1.5 | 6/6 | 3-3-0 | 3-3-0 | 0 |
| nba | Bam Adebayo | threes | 1.5 | 6/6 | 4-2-0 | 4-2-0 | 0 |

## Clean enough to feature

Every past game has a usable pregame quote and its settled value matches the published log.

- **Stephon Castle points rebounds assists (NBA), today 28.5:** over the recorded line 1 of 7, over today's line 6 of 7. Games: 29 vs 35.5, 43 vs 31.5, 31 vs 32.5, 29 vs 30.5, 29 vs 31.5, 34 vs 37.5, 22 vs 30.5.
- **Brandin Podziemski steals (NBA), today 0.5:** over the recorded line 1 of 6, over today's line 4 of 6. Games: 0 vs 1.5, 3 vs 0.5, 1 vs 1.5, 1 vs 1.5, 1 vs 1.5, 0 vs 0.5.
- **Devin Vassell points rebounds assists (NBA), today 17.5:** over the recorded line 1 of 6, over today's line 4 of 6. Games: 18 vs 23.5, 18 vs 20.5, 18 vs 21.5, 13 vs 18.5, 32 vs 19.5, 10 vs 18.5.
- **Bam Adebayo points rebounds assists (NBA), today 30.5:** over the recorded line 3 of 6, over today's line 5 of 6. Games: 38 vs 32.5, 36 vs 31.5, 32 vs 32.5, 47 vs 30.5, 32 vs 32.5, 17 vs 32.5.
- **Giannis Antetokounmpo points (NBA), today 26.5:** over the recorded line 2 of 6, over today's line 4 of 6. Games: 28 vs 29.5, 12 vs 28.5, 30 vs 27.5, 33 vs 27.5, 24 vs 28.5, 28 vs 28.5.
- **Victor Wembanyama threes (NBA), today 1.5:** over the recorded line 2 of 6, over today's line 4 of 6. Games: 2 vs 2.5, 2 vs 2.5, 2 vs 1.5, 3 vs 1.5, 0 vs 1.5, 1 vs 1.5.
- **Konata Mumpfield receiving yards (NFL), today 40.5:** over the recorded line 0 of 2, over today's line 2 of 2. Games: 47 vs 51.5, 45 vs 50.5.
- **Kyren Williams rush attempts (NFL), today 5.5:** over the recorded line 0 of 2, over today's line 2 of 2. Games: 6 vs 6.5, 6 vs 8.5.
- **Austin Reaves assists (NBA), today 6.5:** over the recorded line 4 of 6, over today's line 3 of 6. Games: 10 vs 6.5, 4 vs 5.5, 8 vs 5.5, 8 vs 6.5, 6 vs 5.5, 4 vs 5.5.
- **Jared McCain points rebounds assists (NBA), today 20.5:** over the recorded line 4 of 6, over today's line 5 of 6. Games: 22 vs 18.5, 18 vs 20.5, 29 vs 18.5, 28 vs 22.5, 21 vs 21.5, 30 vs 21.5.
- **Julian Champagnie points rebounds assists (NBA), today 17.5:** over the recorded line 3 of 6, over today's line 4 of 6. Games: 12 vs 17.5, 15 vs 17.5, 19 vs 17.5, 34 vs 18.5, 19 vs 22.5, 20 vs 17.5.
- **Klay Thompson points (NBA), today 13.5:** over the recorded line 3 of 6, over today's line 4 of 6. Games: 14 vs 13.5, 11 vs 12.5, 14 vs 14.5, 11 vs 13.5, 18 vs 13.5, 14 vs 13.5.

## What this audit could not check

- No first-seen time is stored: the ingest overwrites `captured_at` on every scrape, so a line last seen after the start may also have been offered before it, and we cannot prove it. (--db mode reads odds snapshots for a first-seen bound.)
- Bovada has no raw payload archive, so its recorded lines can only be checked for internal consistency, not against the provider's own capture.
- RotoWire quotes were not compared with the archived relay payload (needs --db and --rotowire-archive on the server).
- The settled-value check against published logs covers the first 120 props on today's board, not every unit.
