Feature: Search the Spoticar Belgium stock
  As a buyer around Berlaar
  I want to search Spoticar's used cars with filters and a radius
  So that I only see cars at dealers I am willing to visit

  Background:
    Given the Spoticar stock
      | id         | make      | model | version     | fuel       | price | km    | year | dealer                  | city     | lat   | lon  |
      | 1200000001 | Peugeot   | 208   | e-208 GT    | Elektrisch | 21000 | 30000 | 2022 | Spoticar Test Lier      | Lier     | 51.13 | 4.57 |
      | 1200000002 | Opel      | Corsa | Corsa-e GS  | Elektrisch | 18000 | 45000 | 2021 | Spoticar Barto Turnhout | Turnhout | 51.30 | 4.93 |
      | 1200000003 | Citroën   | C3    | ë-C3 Max    | Elektrisch | 23000 | 9000  | 2025 | SPOTICAR VAN ACKER      | Lokeren  | 51.10 | 3.99 |
      | 1200000004 | Fiat      | 500   | 500e Icon   | Elektrisch | 19000 | 20000 | 2023 | Spoticar Luik           | Luik     | 50.63 | 5.57 |
      | 1200000005 | Kia       | Niro  | EV Pulse    | Elektrisch | 25000 | 40000 | 2022 | Spoticar Test Lier      | Lier     | 51.13 | 4.57 |
      | 1200000007 | Peugeot   | 5008  | GT \| 4x4 \| WP \| 360° | Elektrisch | 44990 | 4764 | 2025 | Spoticar Barto Turnhout | Turnhout | 51.30 | 4.93 |
      | 1200000008 | Fiat      | Grande Panda | La Prima verwacht | Diesel | 21898 | 10 | 2025 | Spoticar Test Lier | Lier | 51.13 | 4.57 |
      | 1200000009 | Citroën   | Berlingo | BlueHDi Feel | Diesel | 17500 | 60000 | 2021 | Spoticar Test Lier | Lier | 51.13 | 4.57 |
      | 1200000006 | Peugeot   | 3008  | 1.2 Allure  | Benzine    | 20000 | 50000 | 2021 | Spoticar Test Lier      | Lier     | 51.13 | 4.57 |

  Scenario: Electric cars within 50 km of Berlaar, nearest first
    When I search with fuel "elektrisch", postcode "2590" and radius 50
    Then I get the cars 1200000001, 1200000005, 1200000002, 1200000007, 1200000003 in that order
    And every car has a distance in km
    And the site was asked for fuel "elektrisch"

  Scenario: Only Stellantis brands
    When I search with fuel "EV", postcode "2590", radius 50 and stellantis only
    Then I get the cars 1200000001, 1200000002, 1200000007, 1200000003 in that order
    And every car is marked as Stellantis

  Scenario: Model filter ignores case, accents and dashes
    When I search with fuel "elektrisch" and model "E-C3"
    Then I get the cars 1200000003 in that order

  Scenario: Price, year and mileage filters are applied even if the site ignores them
    Given the site ignores the "max_price" filter
    When I search with fuel "elektrisch", price 19000 to 22000, year 2022 to 2025 and at most 35000 km
    Then I get the cars 1200000004, 1200000001 in that order

  Scenario Outline: Each filter is re-checked locally when the site ignores it
    Given the site ignores every filter except fuel
    When I search with fuel "elektrisch" and <filter>
    Then I get the cars <cars> in that order

    Examples:
      | filter                | cars                               |
      | price 22000 to 30000  | 1200000003, 1200000005             |
      | price 0 to 19500      | 1200000002, 1200000004             |
      | year 2023 to 2030     | 1200000004, 1200000003, 1200000007 |
      | year 2000 to 2022     | 1200000002, 1200000001, 1200000005 |
      | at most 25000 km      | 1200000004, 1200000003, 1200000007 |
      | make "kia"            | 1200000005                         |

  Scenario: The crawl stops at the last page when the site over-reports its count
    Given the site reports 2 more cars than it shows
    When I search with fuel "elektrisch"
    Then I get 6 cars
    And the result reports 2 missing cars with a warning

  Scenario: A complete crawl reports nothing missing
    When I search with fuel "elektrisch"
    Then the result reports 0 missing cars without a warning

  Scenario: Without a postcode results are sorted by price and limited
    When I search with fuel "elektrisch" and limit 2
    Then I get the cars 1200000002, 1200000004 in that order
    And the result reports 6 cars on the site

  Scenario: Options named in the title are flagged in search results
    When I search with fuel "elektrisch" and make "peugeot"
    Then car 1200000007 has title flags heat pump true, tow hitch unknown, 360 camera true
    And car 1200000001 has title flags heat pump unknown, tow hitch unknown, 360 camera unknown

  Scenario: Only cars whose title names a heat pump
    When I search with fuel "elektrisch" and heat pump in the title
    Then I get the cars 1200000007 in that order

  Scenario: Cars that have not arrived yet are flagged
    When I search with fuel "diesel"
    Then car 1200000008 is marked as expected
    And car 1200000009 is not marked as expected

  Scenario: Cars that have not arrived yet can be left out
    When I search with fuel "diesel" and without expected cars
    Then I get the cars 1200000009 in that order

  Scenario: Make filter accepts a spelling without accents
    When I search with fuel "elektrisch" and make "citroen"
    Then I get the cars 1200000003 in that order
    And the site was asked for brand "citroën"

  Scenario: The dealer label is split into name and city
    When I search with fuel "elektrisch" and make "opel"
    Then the first car's dealer is "Spoticar Barto" in "Turnhout"

  Scenario: A crawl stops when pages stop adding new cars
    Given the site shows 1 car per page
    And the site keeps returning the first page
    When I search with fuel "elektrisch"
    Then I get 1 cars
    And at most 3 result pages were fetched

  Scenario: The page cap marks the result as truncated
    When I search with fuel "elektrisch" and at most 1 page
    Then the result is truncated
    And the result reports 3 missing cars with a warning about max_pages

  Scenario Outline: Invalid searches are refused
    When I search with <arguments>
    Then the search fails with "<message>"

    Examples:
      | arguments                          | message                   |
      | fuel "steam"                       | unknown fuel              |
      | fuel "elektrisch" and postcode "9" | unknown Belgian postcode  |
      | fuel "elektrisch" and radius 10    | radius_km needs a postcode |
      | no filters                         | give at least one of      |
