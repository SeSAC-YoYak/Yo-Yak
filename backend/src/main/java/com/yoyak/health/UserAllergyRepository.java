package com.yoyak.health;

import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface UserAllergyRepository extends JpaRepository<UserAllergy, Long> {

    List<UserAllergy> findAllByDeviceUserId(Long deviceUserId);

    // 통째로 바꾸기 전에 DELETE 한 번으로 지운다
    @Modifying(flushAutomatically = true)
    @Query("delete from UserAllergy e where e.deviceUser.id = :deviceUserId")
    void deleteAllByDeviceUserId(@Param("deviceUserId") Long deviceUserId);

    // dur_ingredient는 데이터 담당 표라 엔티티 없이 있는지만 확인한다. 외래 키 오류(500)를 400으로 막으려고
    @Query(value = "select exists(select 1 from dur_ingredient where ingredient_code = :ingredientCode)",
        nativeQuery = true)
    boolean existsDurIngredient(@Param("ingredientCode") String ingredientCode);
}
