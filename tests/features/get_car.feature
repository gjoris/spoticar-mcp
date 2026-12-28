Feature: Car details
  As a buyer
  I want the equipment, battery health, warranty and dealer address of one car
  So that I can decide whether it is worth a visit

  Background:
    Given the Spoticar stock
      | id         | make    | model | version  | fuel       | price | km    | year | dealer             | city | lat   | lon  |
      | 1200000001 | Peugeot | 208   | e-208 GT | Elektrisch | 21000 | 30000 | 2022 | Spoticar Test Lier | Lier | 51.13 | 4.57 |
      | 1200000003 | Opel    | Frontera | BEV 44kWh GS Verwacht | Elektrisch | 23098 | 10 | 2025 | SPOTICAR VAN MOSSEL SCHRIEK | Schriek | 51.04 | 4.68 |
      | 1200000002 | Peugeot | 5008  | GT \| 360° \| WP | Elektrisch | 40900 | 10000 | 2026 | Spoticar Barto Turnhout | Turnhout | 51.30 | 4.93 |
    And car 1200000001 has the equipment "Warmtepomp; Trekhaak afneembaar; Bluetooth"

  Scenario: Details of a car found by search
    Given I searched for electric cars
    When I ask for car "1200000001"
    Then the car has a 12 month warranty
    And the car is not marked as expected
    And the battery state of health is 95 percent
    And the flags are heat pump true, tow hitch true, 360 camera unknown
    And the dealer is "Spoticar Test" at "TESTSTRAAT 1", "2500" "Lier"

  Scenario: Flags say where they come from
    Given I searched for electric cars
    When I ask for car "1200000001"
    Then the heat pump evidence is "equipment: Warmtepomp"
    And the 360 camera evidence is empty

  Scenario: Options named only in the title still count
    Given I searched for electric cars
    When I ask for car "1200000002"
    Then the flags are heat pump true, tow hitch unknown, 360 camera true
    And the heat pump evidence is "title: WP"

  Scenario: A car that has not arrived yet is flagged
    Given I searched for electric cars
    When I ask for car "1200000003"
    Then the car is marked as expected

  Scenario: A car URL works without a prior search
    When I ask for the URL of car 1200000001
    Then the car has a 12 month warranty

  Scenario: A bare id needs a prior search
    When I ask for car "1200000001"
    Then the request fails with "search_cars first"

  Scenario: A bare id keeps working after a restart
    Given I searched for electric cars
    And the server restarts
    When I ask for car "1200000001"
    Then the car has a 12 month warranty

  Scenario: A sold car is reported as no longer online
    Given I searched for electric cars
    And car 1200000001 has been sold
    When I ask for car "1200000001"
    Then the request fails with "no longer online"

  Scenario Outline: Only spoticar.be car pages are accepted
    When I ask for car "<car>"
    Then the request fails with "<message>"

    Examples:
      | car                                                         | message                    |
      | https://evil.example/nl/acheter-voiture-occasion/x-1200000001 | only spoticar.be URLs      |
      | /nl/verkooppunten/lier-123                                   | not a Spoticar car page    |
      | peugeot 208                                                  | pass a car id              |
      | https://www.spoticar.be/nl/acheter-voiture-occasion/gone-1299999999 | not found |
